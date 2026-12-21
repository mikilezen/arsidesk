"""FastAPI server for the ArsiDesk local agent runtime."""

from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Path, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr, field_validator

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import AgentState, PolicyDecision, ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.router import LLMRouter
from arsidesk.memory.short_term import ShortTermMemory
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.policy.kill_switch import ControlPlane

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)

_DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "null",
]


def _load_cors_origins() -> list[str]:
    raw = os.getenv("ARSIDESK_CORS_ORIGINS", "").strip()
    if not raw:
        return list(_DEFAULT_CORS_ORIGINS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or list(_DEFAULT_CORS_ORIGINS)


def _load_auth_token() -> str:
    token = os.getenv("ARSIDESK_AGENT_TOKEN", "").strip()
    if token:
        return token
    generated = secrets.token_urlsafe(32)
    logger.warning(
        "ARSIDESK_AGENT_TOKEN is not set; generated an ephemeral session token."
    )
    return generated


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PROVIDER_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_MODEL_RE = re.compile(r"^[a-zA-Z0-9._:/@-]{1,128}$")
_TASK_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _validate_clean_text(value: str, *, field_name: str, max_length: int) -> str:
    if _CONTROL_CHARS_RE.search(value):
        raise ValueError(f"{field_name} contains disallowed control characters.")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} exceeds maximum length of {max_length} characters.")
    return cleaned


class TaskCreateRequest(BaseModel):
    """Payload to start an ArsiDesk agent task."""

    instruction: str = Field(..., min_length=1, max_length=4000)
    provider: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=128)
    fallback_providers: list[str] = Field(default_factory=list, max_length=5)
    authorized_scope: list[str] = Field(default_factory=list, max_length=50)
    plan: list[str] = Field(default_factory=list, max_length=50)
    max_iterations: int = Field(default=20, ge=1, le=100)
    allow_replace_delete: bool = False
    observe_timeout: float = Field(default=15.0, gt=0.0, le=120.0)
    enable_vision_fallback: bool = False
    llm_timeout: float | None = Field(default=None, gt=0.0, le=300.0)

    @field_validator("instruction")
    @classmethod
    def validate_instruction(cls, v: str) -> str:
        return _validate_clean_text(v, field_name="instruction", max_length=4000)

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().casefold()
        if not cleaned:
            return None
        if not _PROVIDER_RE.fullmatch(cleaned):
            raise ValueError("Invalid provider name.")
        return cleaned

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not _MODEL_RE.fullmatch(cleaned):
            raise ValueError("Invalid model identifier.")
        return cleaned

    @field_validator("authorized_scope", "plan")
    @classmethod
    def validate_string_list(cls, items: list[str]) -> list[str]:
        return [
            _validate_clean_text(item, field_name="list item", max_length=512)
            for item in items
        ]


class InterruptRequest(BaseModel):
    """Out-of-band interrupt signal from desktop UI, hotkey, mouse, or audio barge-in."""

    kind: str = Field(default="stop_button", max_length=32)
    delta_px: int = Field(default=0, ge=0, le=10000)
    synthetic: bool = False


class ApprovalRequest(BaseModel):
    """User decision for a pending action approval."""

    approved: bool


class PendingApproval(BaseModel):
    """Details shown to the user when an action requires approval."""

    app: str
    operation: str
    target: Any | None = None
    reason: str = ""
    approval_prompt: str | None = None
    file_path: str | None = None
    recipient: str | None = None


class TaskStatusResponse(BaseModel):
    """Public status snapshot of a submitted agent task."""

    task_id: str
    status: str
    instruction: str
    created_at: str
    current_step: str | None = None
    pending_approval: PendingApproval | None = None
    trace_events: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None


@dataclass
class _TaskRecord:
    task_id: str
    instruction: str
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    status: str = "queued"
    current_step: str | None = "Starting task..."
    pending_approval: PendingApproval | None = None
    trace_events: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    approval_event: threading.Event = field(default_factory=threading.Event)
    approval_decision: bool = False
    pause_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self.pause_event.set()

    def to_response(self) -> TaskStatusResponse:
        with self.lock:
            return TaskStatusResponse(
                task_id=self.task_id,
                status=self.status,
                instruction=self.instruction,
                created_at=self.created_at,
                current_step=self.current_step,
                pending_approval=self.pending_approval,
                trace_events=list(self.trace_events),
                error=self.error,
            )


_PROVIDER_ENV_KEYS = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
}

_PROVIDER_METADATA: dict[str, dict[str, Any]] = {
    "gemini": {
        "name": "Gemini",
        "description": "Google Gemini models (pre-installed).",
        "installedByDefault": True,
        "defaultModels": ["gemini-4-live"],
    },
    "anthropic": {
        "name": "Anthropic",
        "description": "Anthropic Claude models.",
        "installedByDefault": False,
        "defaultModels": [],
    },
    "openai": {
        "name": "OpenAI",
        "description": "OpenAI GPT and reasoning models.",
        "installedByDefault": False,
        "defaultModels": [],
    },
    "groq": {
        "name": "Groq",
        "description": "Ultra-fast inference via Groq Cloud.",
        "installedByDefault": False,
        "defaultModels": [],
    },
    "openrouter": {
        "name": "OpenRouter",
        "description": "Unified gateway to multiple model providers.",
        "installedByDefault": False,
        "defaultModels": [],
    },
    "nvidia": {
        "name": "NVIDIA",
        "description": "NVIDIA NIM inference API (OpenAI-compatible).",
        "installedByDefault": False,
        "defaultModels": [],
    },
}


class ProviderKeysUpdateRequest(BaseModel):
    """Runtime API key updates pushed from the desktop secure store."""

    keys: dict[str, str] = Field(default_factory=dict)


class ProviderKeyCheckRequest(BaseModel):
    """Payload for validating a provider API key via its models list endpoint."""

    api_key: SecretStr | None = None
    model: str | None = None


def _is_api_text_llm(item: Any) -> bool:
    """Use API-returned metadata (when present) to keep text/multimodal LLMs."""
    arch = getattr(item, "architecture", None)
    if arch is None and hasattr(item, "model_extra") and isinstance(item.model_extra, dict):
        arch = item.model_extra.get("architecture")
    if isinstance(arch, dict):
        out_mods = arch.get("output_modalities")
        if isinstance(out_mods, list) and out_mods:
            return any(str(m).lower() == "text" for m in out_mods)
    return True


def _rank_frontier_models(items: list[tuple[str, int]]) -> list[str]:
    """Sort models newest/frontier first."""
    def sort_key(entry: tuple[str, int]) -> tuple[int, int, tuple[int, ...], str]:
        model_id, created = entry
        lower = model_id.lower()
        digits = re.findall(r"\d+", lower)
        has_version = 0 if digits else 1
        version_nums = tuple(-int(n) for n in digits[:3])
        return (-created, has_version, version_nums, lower)

    return [model_id for model_id, _ in sorted(items, key=sort_key)]


def _fetch_provider_models(provider_id: str) -> tuple[list[str], str | None]:
    meta = _PROVIDER_METADATA.get(provider_id)
    if meta is None:
        return [], f"Unknown provider {provider_id!r}."
    defaults = list(meta["defaultModels"])
    env_key = _PROVIDER_ENV_KEYS.get(provider_id, "")
    api_key = os.getenv(env_key, "").strip() if env_key else ""
    if not api_key and provider_id != "openrouter":
        return defaults, None

    try:
        fetched: list[str] = []
        if provider_id == "gemini":
            from google import genai

            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            raw_items: list[tuple[str, int]] = []
            for item in client.models.list():
                methods = getattr(item, "supported_actions", None) or getattr(
                    item, "supported_generation_methods", None
                ) or []
                if not methods or any(
                    "generatecontent" in str(m).lower() or "bidigeneratecontent" in str(m).lower()
                    for m in methods
                ):
                    name = str(getattr(item, "name", "")).removeprefix("models/").strip()
                    if name:
                        raw_items.append((name, 0))
            fetched = _rank_frontier_models(raw_items)
        elif provider_id == "anthropic":
            try:
                from anthropic import Anthropic

                client = Anthropic(api_key=api_key, timeout=8.0)
                page = client.models.list()
                raw_items = [
                    (str(getattr(item, "id", "")).strip(), 0)
                    for item in getattr(page, "data", page)
                    if getattr(item, "id", None)
                ]
                fetched = _rank_frontier_models(raw_items)
            except ImportError:
                import httpx

                resp = httpx.get(
                    "https://api.anthropic.com/v1/models",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    timeout=8.0,
                )
                resp.raise_for_status()
                raw_items = [
                    (str(item.get("id", "")).strip(), 0)
                    for item in resp.json().get("data", [])
                    if item.get("id")
                ]
                fetched = _rank_frontier_models(raw_items)
        elif provider_id == "openai":
            from openai import OpenAI

            client = OpenAI(api_key=api_key, timeout=8.0)
            page = client.models.list()
            raw_items = [
                (
                    str(getattr(item, "id", "")).strip(),
                    int(getattr(item, "created", 0) or 0),
                )
                for item in getattr(page, "data", page)
                if getattr(item, "id", None)
            ]
            fetched = _rank_frontier_models(raw_items)
        elif provider_id == "groq":
            from groq import Groq

            client = Groq(api_key=api_key, timeout=8.0)
            page = client.models.list()
            raw_items = [
                (
                    str(getattr(item, "id", "")).strip(),
                    int(getattr(item, "created", 0) or 0),
                )
                for item in getattr(page, "data", page)
                if getattr(item, "id", None)
            ]
            fetched = _rank_frontier_models(raw_items)
        elif provider_id == "openrouter":
            from openai import OpenAI

            client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key or "openrouter-public",
                timeout=8.0,
            )
            page = client.models.list()
            raw_items = [
                (
                    str(getattr(item, "id", "")).strip(),
                    int(getattr(item, "created", 0) or 0),
                )
                for item in getattr(page, "data", page)
                if getattr(item, "id", None) and _is_api_text_llm(item)
            ]
            fetched = _rank_frontier_models(raw_items)
        elif provider_id == "nvidia":
            from openai import OpenAI

            client = OpenAI(
                base_url="https://integrate.api.nvidia.com/v1",
                api_key=api_key,
                timeout=20.0,
            )
            page = client.models.list()
            raw_items = [
                (
                    str(getattr(item, "id", "")).strip(),
                    int(getattr(item, "created", 0) or 0),
                )
                for item in getattr(page, "data", page)
                if getattr(item, "id", None)
            ]
            fetched = _rank_frontier_models(raw_items)

        merged: list[str] = []
        seen: set[str] = set()
        for model_id in [*defaults, *fetched]:
            if model_id and model_id not in seen:
                seen.add(model_id)
                merged.append(model_id)
        return merged, None
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to fetch live models for %s: %s", provider_id, exc)
        return defaults, str(exc)


def _load_provider_catalog() -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = []
    for provider_id, meta in _PROVIDER_METADATA.items():
        env_key = _PROVIDER_ENV_KEYS.get(provider_id, "")
        catalog.append(
            {
                "id": provider_id,
                "name": meta["name"],
                "description": meta["description"],
                "installedByDefault": bool(meta["installedByDefault"]),
                "models": list(meta["defaultModels"]),
                "configured": bool(env_key and os.getenv(env_key)),
            }
        )
    return catalog


def _run_task_worker(
    record: _TaskRecord,
    request: TaskCreateRequest,
    short_term_memory: ShortTermMemory,
    control_plane: ControlPlane | None = None,
) -> None:
    try:
        with record.lock:
            record.status = "running"
            record.current_step = "Initializing planner..."

        if request.llm_timeout is not None:
            os.environ["ARSIDESK_LLM_TIMEOUT"] = str(request.llm_timeout)

        active_provider = (
            request.provider or os.getenv("ARSIDESK_LLM_PROVIDER", "")
        ).strip().casefold() or None
        if request.model:
            # Set before LLMRouter.with_defaults() so newly constructed providers pick it up.
            target_provider = (active_provider or "groq").upper()
            os.environ[f"ARSIDESK_{target_provider}_MODEL"] = request.model
        router = LLMRouter.with_defaults(default_provider=active_provider)
        router.get()

        def on_step(label: str, payload: dict[str, Any]) -> None:
            with record.lock:
                record.current_step = label
                if "trace_events" in payload:
                    record.trace_events = list(payload["trace_events"])

        def pause_check() -> None:
            record.pause_event.wait()

        def approval_callback(action: ProposedAction, decision: PolicyDecision) -> bool:
            with record.lock:
                record.approval_event.clear()
                record.approval_decision = False
                record.status = "awaiting_approval"
                record.current_step = f"Awaiting approval for {action.app}.{action.operation}"
                record.pending_approval = PendingApproval(
                    app=action.app,
                    operation=action.operation,
                    target=action.target,
                    reason=action.reason,
                    approval_prompt=decision.approval_prompt,
                    file_path=action.file_path,
                    recipient=action.recipient,
                )

            approved = False
            if record.approval_event.wait(timeout=300.0):
                with record.lock:
                    approved = record.approval_decision

            with record.lock:
                record.pending_approval = None
                record.status = "running" if approved else "rejected"
                record.current_step = (
                    f"Approved {action.app}.{action.operation}"
                    if approved
                    else f"Rejected {action.app}.{action.operation}"
                )
            return approved

        # Do not auto-rotate to other providers; use only what was explicitly selected.
        planner = TaskPlanner(router, fallback_providers=list(request.fallback_providers))
        executor = ActionExecutor(ToolRouter())
        policy_engine = PolicyEngine(
            PolicyConfig(
                allow_replace_delete=request.allow_replace_delete,
                authorized_scope=list(request.authorized_scope),
            )
        )
        selected_gemini_model = (
            request.model or os.getenv("ARSIDESK_GEMINI_MODEL", "")
        ).strip()
        disable_live = os.getenv("ARSIDESK_DISABLE_LIVE_LOOP", "").strip() == "1"
        if active_provider == "gemini" and not disable_live:
            import asyncio

            from arsidesk.agent.live_loop import DEFAULT_LIVE_MODEL, LiveVideoAgentLoop

            live_model = (
                selected_gemini_model
                if "live" in selected_gemini_model.casefold()
                else os.getenv("ARSIDESK_GEMINI_LIVE_MODEL", DEFAULT_LIVE_MODEL)
            )
            live_loop = LiveVideoAgentLoop(
                executor=executor,
                policy_engine=policy_engine,
                approval_callback=approval_callback,
                on_step=on_step,
                pause_check=pause_check,
                model=live_model,
                max_iterations=request.max_iterations,
                control_plane=control_plane,
            )
            result = asyncio.run(
                live_loop.run(
                    task_id=record.task_id,
                    instruction=request.instruction,
                    authorized_scope=list(request.authorized_scope),
                )
            )
        else:
            graph = ArsiDeskGraph(
                planner=planner,
                executor=executor,
                policy_engine=policy_engine,
                approval_callback=approval_callback,
                on_step=on_step,
                pause_check=pause_check,
                observe_timeout=request.observe_timeout,
                enable_vision_fallback=request.enable_vision_fallback,
                enable_tool_discovery=True,
            )
            initial_state: AgentState = {
                "task_id": record.task_id,
                "instruction": request.instruction,
                "plan": list(request.plan),
                "short_term_memory": short_term_memory.format_context(),
                "authorized_scope": list(request.authorized_scope),
                "max_iterations": request.max_iterations,
            }
            result = graph.invoke(initial_state)
        with record.lock:
            record.status = str(result.get("status") or "completed")
            record.trace_events = list(result.get("trace_events") or [])
            record.error = result.get("error")
            record.pending_approval = None
            record.current_step = (
                "Completed"
                if record.status == "completed"
                else (record.error or f"Finished ({record.status})")
            )
            summary = record.current_step or record.status
        short_term_memory.add(
            task_id=record.task_id,
            instruction=request.instruction,
            status=record.status,
            summary=summary,
        )
    except Exception as exc:
        logger.exception("Task %s failed", record.task_id)
        with record.lock:
            record.status = "failed"
            record.error = str(exc)
            record.pending_approval = None
            record.current_step = f"Failed: {exc}"
        short_term_memory.add(
            task_id=record.task_id,
            instruction=request.instruction,
            status="failed",
            summary=str(exc),
        )


def create_app(
    *,
    auth_token: str | None = None,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    """Create and configure the ArsiDesk local agent FastAPI application."""
    expected_token = auth_token or _load_auth_token()
    allowed_origins = cors_origins if cors_origins is not None else _load_cors_origins()

    app = FastAPI(title="ArsiDesk Agent API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    tasks: dict[str, _TaskRecord] = {}
    tasks_lock = threading.Lock()
    short_term_memory = ShortTermMemory(max_items=10)
    control_plane = ControlPlane(mouse_deadzone_px=4, double_esc_window_ms=1000.0)

    def require_auth(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),  # noqa: B008
    ) -> None:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing bearer token.",
            )
        if not hmac.compare_digest(credentials.credentials, expected_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid bearer token.",
            )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/interrupt", dependencies=[Depends(require_auth)])
    def get_interrupt_state() -> dict[str, Any]:
        evt = control_plane.last_event
        return {
            "cancel_epoch": control_plane.snapshot_epoch(),
            "last_event": (
                {"epoch": evt.epoch, "kind": evt.kind, "timestamp_ms": evt.timestamp_ms}
                if evt is not None
                else None
            ),
        }

    @app.post("/interrupt", dependencies=[Depends(require_auth)])
    def trigger_interrupt(payload: InterruptRequest) -> dict[str, Any]:
        kind = payload.kind.strip().casefold()
        if kind == "mouse_override":
            cancelled = control_plane.trigger_mouse_override(
                payload.delta_px, synthetic=payload.synthetic
            )
        elif kind == "double_esc":
            cancelled = control_plane.trigger_esc_key()
        elif kind == "audio_barge_in":
            cancelled = control_plane.trigger_audio_barge_in()
        elif kind == "stop_button":
            cancelled = control_plane.trigger_stop_button()
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported interrupt kind {payload.kind!r}.",
            )
        evt = control_plane.last_event
        return {
            "cancelled": cancelled,
            "cancel_epoch": control_plane.snapshot_epoch(),
            "last_event": (
                {"epoch": evt.epoch, "kind": evt.kind, "timestamp_ms": evt.timestamp_ms}
                if evt is not None
                else None
            ),
        }

    @app.get("/providers", dependencies=[Depends(require_auth)])
    def list_providers() -> dict[str, Any]:
        return {"providers": _load_provider_catalog()}

    @app.post("/providers/keys", dependencies=[Depends(require_auth)])
    def update_provider_keys(payload: ProviderKeysUpdateRequest) -> dict[str, Any]:
        for raw_provider, raw_key in payload.keys.items():
            provider_id = raw_provider.strip().casefold()
            env_key = _PROVIDER_ENV_KEYS.get(provider_id)
            if not env_key:
                continue
            cleaned = raw_key.strip()
            if cleaned:
                os.environ[env_key] = cleaned
            else:
                os.environ.pop(env_key, None)
        return {"providers": _load_provider_catalog()}

    @app.get("/providers/{provider_id}/models", dependencies=[Depends(require_auth)])
    def list_provider_models(provider_id: str) -> dict[str, Any]:
        key = provider_id.strip().casefold()
        if key not in _PROVIDER_METADATA:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown provider {provider_id!r}.",
            )
        models, error = _fetch_provider_models(key)
        return {"provider": key, "models": models, "error": error}

    @app.post("/providers/{provider_id}/check", dependencies=[Depends(require_auth)])
    async def check_provider_key(
        provider_id: str,
        payload: ProviderKeyCheckRequest,
    ) -> dict[str, Any]:
        key_id = provider_id.strip().casefold()
        meta = _PROVIDER_METADATA.get(key_id)
        if meta is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown provider {provider_id!r}.",
            )

        raw_key = payload.api_key.get_secret_value().strip() if payload.api_key else ""
        if not raw_key:
            env_key = _PROVIDER_ENV_KEYS.get(key_id, "")
            raw_key = os.getenv(env_key, "").strip() if env_key else ""

        if not raw_key:
            return {"valid": False, "message": "No API key provided"}

        import httpx

        url = ""
        headers: dict[str, str] = {}
        params: dict[str, str] = {}
        if key_id == "openai":
            url = "https://api.openai.com/v1/models"
            headers = {"Authorization": f"Bearer {raw_key}"}
        elif key_id == "groq":
            url = "https://api.groq.com/openai/v1/models"
            headers = {"Authorization": f"Bearer {raw_key}"}
        elif key_id == "openrouter":
            url = "https://openrouter.ai/api/v1/models"
            headers = {"Authorization": f"Bearer {raw_key}"}
        elif key_id == "nvidia":
            url = "https://integrate.api.nvidia.com/v1/models"
            headers = {"Authorization": f"Bearer {raw_key}"}
        elif key_id == "anthropic":
            url = "https://api.anthropic.com/v1/models"
            headers = {"x-api-key": raw_key, "anthropic-version": "2023-06-01"}
        elif key_id == "gemini":
            url = "https://generativelanguage.googleapis.com/v1beta/models"
            params = {"key": raw_key}

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, headers=headers, params=params)
        except (httpx.HTTPError, OSError) as exc:
            return {"valid": False, "message": f"Connection failed: {exc}"}

        if response.status_code == 401 or (key_id == "gemini" and response.status_code == 400):
            return {"valid": False, "message": "Invalid API key"}
        if response.status_code == 403:
            return {"valid": False, "message": "Access or permission denied"}
        if response.status_code == 429:
            return {"valid": False, "message": "Rate limit or quota issue"}
        if response.status_code != 200:
            return {
                "valid": False,
                "message": f"{meta['name']} returned HTTP {response.status_code}",
            }

        body = response.json()
        raw_items: list[tuple[str, int]] = []
        if key_id == "gemini":
            for item in body.get("models", []):
                methods = item.get("supportedGenerationMethods") or []
                if not methods or any(
                    "generatecontent" in str(m).lower() or "bidigeneratecontent" in str(m).lower()
                    for m in methods
                ):
                    name = str(item.get("name", "")).removeprefix("models/").strip()
                    if name:
                        raw_items.append((name, 0))
        else:
            for item in body.get("data", []):
                model_id = str(item.get("id", "")).strip()
                if model_id:
                    raw_items.append((model_id, int(item.get("created", 0) or 0)))

        model_ids = _rank_frontier_models(raw_items)

        if key_id == "nvidia":
            candidates = (
                [payload.model]
                if payload.model and payload.model in model_ids
                else model_ids[:3]
            )
            if candidates:
                last_status = 0
                last_detail = ""
                last_error = ""
                async with httpx.AsyncClient(timeout=6.0) as client:
                    for candidate_model in candidates:
                        try:
                            async with client.stream(
                                "POST",
                                "https://integrate.api.nvidia.com/v1/chat/completions",
                                headers={
                                    "Authorization": f"Bearer {raw_key}",
                                    "Content-Type": "application/json",
                                },
                                json={
                                    "model": candidate_model,
                                    "messages": [{"role": "user", "content": "hi"}],
                                    "max_tokens": 1,
                                    "stream": True,
                                },
                            ) as auth_resp:
                                last_status = auth_resp.status_code
                                if last_status == 200:
                                    last_error = ""
                                    break
                                raw_body = (await auth_resp.aread()).decode("utf-8", errors="replace")
                                try:
                                    err_body = json.loads(raw_body)
                                    last_detail = str(
                                        err_body.get("detail")
                                        or (err_body.get("error") or {}).get("message")
                                        or err_body.get("title")
                                        or ""
                                    ).strip()
                                except Exception:  # noqa: BLE001
                                    last_detail = raw_body.strip()[:200]
                                if last_status == 401:
                                    return {"valid": False, "message": "Invalid API key"}
                                if last_status == 403 and "authorization failed" in last_detail.lower():
                                    return {"valid": False, "message": "Invalid API key"}
                        except httpx.TimeoutException:
                            last_error = "Connection timed out"
                            continue
                        except (httpx.HTTPError, OSError) as exc:
                            last_error = f"Connection failed: {exc}"
                            continue
                if last_status == 0 and last_error:
                    return {"valid": False, "message": last_error}
                if last_status == 403:
                    return {
                        "valid": False,
                        "message": last_detail or "Access or permission denied",
                    }
                if last_status == 429:
                    return {"valid": False, "message": "Rate limit or quota issue"}

        return {
            "valid": True,
            "message": "API key is valid",
            "model_available": (payload.model in model_ids if payload.model else None),
            "models": model_ids,
        }

    @app.get("/memory/short-term", dependencies=[Depends(require_auth)])
    def get_short_term_memory() -> dict[str, Any]:
        return {"entries": short_term_memory.list_entries()}

    @app.delete("/memory/short-term", dependencies=[Depends(require_auth)])
    def clear_short_term_memory() -> dict[str, str]:
        short_term_memory.clear()
        return {"status": "cleared"}

    @app.get(
        "/tasks",
        response_model=list[TaskStatusResponse],
        dependencies=[Depends(require_auth)],
    )
    def list_tasks() -> list[TaskStatusResponse]:
        with tasks_lock:
            records = list(tasks.values())
        return [record.to_response() for record in reversed(records)]

    @app.post(
        "/tasks",
        response_model=TaskStatusResponse,
        status_code=status.HTTP_202_ACCEPTED,
        dependencies=[Depends(require_auth)],
    )
    def create_task(payload: TaskCreateRequest) -> TaskStatusResponse:
        if payload.provider is not None:
            router = LLMRouter.with_defaults(default_provider=payload.provider)
            try:
                router.get(payload.provider)
            except KeyError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

        active_provider = (payload.provider or os.getenv("ARSIDESK_LLM_PROVIDER", "groq")).casefold()
        env_key = _PROVIDER_ENV_KEYS.get(active_provider)
        if env_key and not os.getenv(env_key, "").strip():
            meta = _PROVIDER_METADATA.get(active_provider, {})
            label = meta.get("name") or active_provider
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{label} API key ({env_key}) is not set. Save your API key in Settings first.",
            )

        task_id = f"task-{uuid.uuid4().hex[:8]}"
        record = _TaskRecord(task_id=task_id, instruction=payload.instruction)
        with tasks_lock:
            tasks[task_id] = record

        worker = threading.Thread(
            target=_run_task_worker,
            args=(record, payload, short_term_memory, control_plane),
            daemon=True,
        )
        worker.start()
        return record.to_response()

    @app.get(
        "/tasks/{task_id}",
        response_model=TaskStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def get_task(
        task_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    ) -> TaskStatusResponse:
        with tasks_lock:
            record = tasks.get(task_id)
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
        return record.to_response()

    @app.post(
        "/tasks/{task_id}/approve",
        response_model=TaskStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def approve_task(
        payload: ApprovalRequest,
        task_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    ) -> TaskStatusResponse:
        with tasks_lock:
            record = tasks.get(task_id)
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

        with record.lock:
            if record.status != "awaiting_approval":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Task is not awaiting approval.",
                )
            record.approval_decision = payload.approved
            record.approval_event.set()
        return record.to_response()

    @app.post(
        "/tasks/{task_id}/pause",
        response_model=TaskStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def pause_task(
        task_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    ) -> TaskStatusResponse:
        with tasks_lock:
            record = tasks.get(task_id)
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

        with record.lock:
            if record.status not in {"queued", "running"}:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Task is not currently running.",
                )
            record.pause_event.clear()
            record.status = "paused"
            record.current_step = "Paused"
        return record.to_response()

    @app.post(
        "/tasks/{task_id}/resume",
        response_model=TaskStatusResponse,
        dependencies=[Depends(require_auth)],
    )
    def resume_task(
        task_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    ) -> TaskStatusResponse:
        with tasks_lock:
            record = tasks.get(task_id)
        if record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

        with record.lock:
            if record.status != "paused":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Task is not paused.",
                )
            record.status = "running"
            record.current_step = "Resuming..."
            record.pause_event.set()
        return record.to_response()

    return app
