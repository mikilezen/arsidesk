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
from pydantic import BaseModel, Field, field_validator

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import AgentState, PolicyDecision, ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.gemini import GeminiProvider
from arsidesk.llm.groq import GroqProvider
from arsidesk.llm.openai import OpenAIProvider
from arsidesk.llm.openrouter import OpenRouterProvider
from arsidesk.llm.router import LLMRouter
from arsidesk.memory.short_term import ShortTermMemory
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.storage.secrets import (
    delete_provider_api_key,
    get_provider_api_key,
    mask_secret_hint,
    set_provider_api_key,
)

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


class ProviderConfigItem(BaseModel):
    """Runtime provider configuration pushed from Electron system storage."""

    id: str = Field(..., min_length=1, max_length=32)
    label: str | None = Field(default=None, max_length=64)
    kind: str = Field(default="openai-compatible", max_length=32)
    api_key: str | None = Field(default=None, max_length=512)
    base_url: str | None = Field(default=None, max_length=512)
    models: list[str] = Field(default_factory=list, max_length=50)
    enabled: bool = True

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        cleaned = v.strip().casefold()
        if not _PROVIDER_RE.fullmatch(cleaned):
            raise ValueError("Invalid provider id.")
        return cleaned

    @field_validator("models")
    @classmethod
    def validate_models(cls, items: list[str]) -> list[str]:
        out: list[str] = []
        for item in items:
            cleaned = item.strip()
            if not cleaned or not _MODEL_RE.fullmatch(cleaned):
                raise ValueError(f"Invalid model identifier: {item!r}")
            out.append(cleaned)
        return out


class ProviderConfigUpdateRequest(BaseModel):
    """Batch update of provider configurations from Electron."""

    providers: list[ProviderConfigItem] = Field(default_factory=list, max_length=50)


def _validate_base_url_value(v: str | None) -> str | None:
    if v is None:
        return None
    if _CONTROL_CHARS_RE.search(v):
        raise ValueError("base_url contains disallowed control characters.")
    cleaned = v.strip()
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        raise ValueError("base_url must start with http:// or https://.")
    return cleaned


class ProviderSingleConfigRequest(BaseModel):
    """Update configuration for a single provider."""

    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False
    base_url: str | None = Field(default=None, max_length=512)
    models: list[str] | None = Field(default=None, max_length=50)
    label: str | None = Field(default=None, max_length=64)
    kind: str | None = Field(default=None, max_length=32)
    enabled: bool | None = None

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str | None) -> str | None:
        return _validate_base_url_value(v)

    @field_validator("models")
    @classmethod
    def validate_models(cls, items: list[str] | None) -> list[str] | None:
        if items is None:
            return None
        out: list[str] = []
        for item in items:
            cleaned = item.strip()
            if not cleaned or not _MODEL_RE.fullmatch(cleaned):
                raise ValueError(f"Invalid model identifier: {item!r}")
            out.append(cleaned)
        return out

    @field_validator("label")
    @classmethod
    def validate_label(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_clean_text(v, field_name="label", max_length=64)


class ProviderTestRequest(BaseModel):
    """Optional overrides when testing a provider connection."""

    api_key: str | None = Field(default=None, max_length=512)
    base_url: str | None = Field(default=None, max_length=512)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str | None) -> str | None:
        return _validate_base_url_value(v)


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
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

_PROVIDER_DEFAULT_MODELS = {
    "groq": ["qwen/qwen3.8-27b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
    "gemini": ["gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.5-flash"],
    "openai": ["gpt-4.1-mini", "gpt-4.1"],
    "openrouter": [
        "meta/muse-ember-1.1:free",
        "meta/muse-ember",
        "meta/muse-spark-open",
    ],
}


def _load_provider_catalog() -> list[dict[str, Any]]:
    raw_json = os.getenv("ARSIDESK_PROVIDERS_JSON", "").strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            logger.warning("Ignoring invalid ARSIDESK_PROVIDERS_JSON.")

    catalog: list[dict[str, Any]] = []
    for provider_id, default_models in _PROVIDER_DEFAULT_MODELS.items():
        env_models = os.getenv(f"ARSIDESK_{provider_id.upper()}_MODELS", "").strip()
        models = (
            [m.strip() for m in env_models.split(",") if m.strip()]
            if env_models
            else list(default_models)
        )
        env_key = _PROVIDER_ENV_KEYS.get(provider_id, "")
        catalog.append(
            {
                "id": provider_id,
                "models": models,
                "configured": bool(env_key and os.getenv(env_key)),
            }
        )
    return catalog


def _load_initial_runtime_providers() -> dict[str, dict[str, Any]]:
    raw_config = os.getenv("ARSIDESK_PROVIDERS_CONFIG_JSON", "").strip()
    if raw_config:
        try:
            parsed = json.loads(raw_config)
            if isinstance(parsed, list):
                store: dict[str, dict[str, Any]] = {}
                for item in parsed:
                    if not isinstance(item, dict) or not item.get("id"):
                        continue
                    pid = str(item["id"]).strip().casefold()
                    store[pid] = {
                        "id": pid,
                        "label": item.get("label") or pid,
                        "kind": str(item.get("kind") or "openai-compatible").casefold(),
                        "api_key": item.get("api_key") or None,
                        "base_url": item.get("base_url") or None,
                        "models": list(item.get("models") or []),
                        "enabled": bool(item.get("enabled", True)),
                    }
                if store:
                    return store
        except json.JSONDecodeError:
            logger.warning("Ignoring invalid ARSIDESK_PROVIDERS_CONFIG_JSON.")

    store = {}
    for item in _load_provider_catalog():
        pid = str(item["id"]).strip().casefold()
        env_key = _PROVIDER_ENV_KEYS.get(pid, "")
        store[pid] = {
            "id": pid,
            "label": pid,
            "kind": pid,
            "api_key": os.getenv(env_key) if env_key else None,
            "base_url": None,
            "models": list(item.get("models") or []),
            "enabled": True,
        }
    return store


def _is_masked_secret(value: str | None) -> bool:
    return bool(value and ("\u2022" in value or "••••" in value))


def _resolve_provider_api_key(
    provider_id: str,
    entry: dict[str, Any] | None = None,
) -> str | None:
    if entry:
        runtime_key = entry.get("api_key")
        if isinstance(runtime_key, str) and runtime_key.strip():
            return runtime_key.strip()
    stored_key = get_provider_api_key(provider_id)
    if stored_key:
        return stored_key
    env_var = _PROVIDER_ENV_KEYS.get(provider_id, "")
    if env_var:
        env_val = os.getenv(env_var, "").strip()
        if env_val:
            return env_val
    return None


def _public_provider_catalog(store: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = []
    for entry in store.values():
        pid = entry["id"]
        effective_key = _resolve_provider_api_key(pid, entry)
        has_key = bool(effective_key)
        has_local_url = bool(entry.get("base_url")) and entry.get("kind") == "openai-compatible"
        catalog.append(
            {
                "id": pid,
                "label": entry.get("label") or pid,
                "kind": entry.get("kind") or pid,
                "installed": bool(entry.get("enabled", True)),
                "base_url": entry.get("base_url"),
                "models": list(entry.get("models") or []),
                "configured": has_key or has_local_url,
                "api_key_hint": mask_secret_hint(effective_key) if effective_key else None,
            }
        )
    return catalog


def _test_provider_connection(
    provider_id: str,
    *,
    kind: str,
    api_key: str | None,
    base_url: str | None,
) -> tuple[bool, str]:
    try:
        if kind in {"openai", "openai-compatible"}:
            from openai import OpenAI

            kwargs: dict[str, Any] = {
                "api_key": api_key or "not-needed",
                "timeout": 10.0,
            }
            if base_url:
                kwargs["base_url"] = base_url
            client = OpenAI(**kwargs)
            client.models.list()
            return True, f"Connected to {provider_id} successfully."
        if kind == "gemini":
            from google import genai

            client = genai.Client(api_key=api_key)
            next(iter(client.models.list()), None)
            return True, f"Connected to {provider_id} successfully."
        if kind == "anthropic":
            import httpx

            if base_url:
                trimmed = base_url.rstrip("/")
                models_url = (
                    f"{trimmed}/models" if trimmed.endswith("/v1") else f"{trimmed}/v1/models"
                )
            else:
                models_url = "https://api.anthropic.com/v1/models"
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    models_url,
                    headers={
                        "x-api-key": api_key or "",
                        "anthropic-version": "2023-06-01",
                    },
                )
                resp.raise_for_status()
            return True, f"Connected to {provider_id} successfully."
        if kind == "groq":
            from groq import Groq

            client = Groq(api_key=api_key, timeout=10.0)
            client.models.list()
            return True, f"Connected to {provider_id} successfully."
        if kind == "openrouter":
            import httpx

            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    "https://openrouter.ai/api/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                resp.raise_for_status()
            return True, f"Connected to {provider_id} successfully."
        return False, f"Unsupported provider kind: {kind}"
    except Exception as exc:  # noqa: BLE001
        return False, f"Connection test failed for {provider_id}: {type(exc).__name__}"


def _build_router_from_store(
    store: dict[str, dict[str, Any]],
    *,
    default_provider: str | None = None,
    selected_model: str | None = None,
) -> LLMRouter:
    router = LLMRouter.with_defaults(default_provider=default_provider)
    for pid, entry in store.items():
        if not entry.get("enabled", True):
            continue
        kind = str(entry.get("kind") or pid).casefold()
        api_key = _resolve_provider_api_key(pid, entry)
        base_url = entry.get("base_url") or None
        models = list(entry.get("models") or [])
        model_for_provider = (
            selected_model
            if selected_model and default_provider and pid == default_provider.casefold()
            else (models[0] if models else None)
        )
        if kind == "openai" or kind == "openai-compatible":
            router.register(
                pid,
                OpenAIProvider(
                    model=model_for_provider,
                    api_key=api_key,
                    base_url=base_url,
                ),
            )
        elif kind == "gemini":
            router.register(pid, GeminiProvider(model=model_for_provider, api_key=api_key))
        elif kind == "anthropic":
            from arsidesk.llm.anthropic import AnthropicProvider

            router.register(
                pid,
                AnthropicProvider(
                    model=model_for_provider,
                    api_key=api_key,
                    base_url=base_url,
                ),
            )
        elif kind == "groq":
            router.register(pid, GroqProvider(model=model_for_provider, api_key=api_key))
        elif kind == "openrouter":
            router.register(pid, OpenRouterProvider(model=model_for_provider, api_key=api_key))
    return router


def _run_task_worker(
    record: _TaskRecord,
    request: TaskCreateRequest,
    short_term_memory: ShortTermMemory,
    runtime_providers: dict[str, dict[str, Any]] | None = None,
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
        if runtime_providers is not None:
            router = _build_router_from_store(
                runtime_providers,
                default_provider=active_provider,
                selected_model=request.model,
            )
        else:
            router = LLMRouter.with_defaults(default_provider=active_provider)
        router.get()

        if request.model:
            provider_key = router.default_provider.upper()
            os.environ[f"ARSIDESK_{provider_key}_MODEL"] = request.model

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
    providers_lock = threading.Lock()
    runtime_providers = _load_initial_runtime_providers()
    short_term_memory = ShortTermMemory(max_items=10)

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

    @app.get("/providers", dependencies=[Depends(require_auth)])
    def list_providers() -> dict[str, Any]:
        with providers_lock:
            return {"providers": _public_provider_catalog(runtime_providers)}

    @app.post("/providers/config", dependencies=[Depends(require_auth)])
    def update_providers_config(payload: ProviderConfigUpdateRequest) -> dict[str, Any]:
        with providers_lock:
            updated_store: dict[str, dict[str, Any]] = {}
            for item in payload.providers:
                updated_store[item.id] = {
                    "id": item.id,
                    "label": item.label or item.id,
                    "kind": item.kind.casefold(),
                    "api_key": item.api_key or None,
                    "base_url": item.base_url or None,
                    "models": list(item.models),
                    "enabled": item.enabled,
                }
                env_key = _PROVIDER_ENV_KEYS.get(item.id)
                if env_key:
                    if item.enabled and item.api_key:
                        os.environ[env_key] = item.api_key
                    else:
                        os.environ.pop(env_key, None)
            runtime_providers.clear()
            runtime_providers.update(updated_store)
            return {"providers": _public_provider_catalog(runtime_providers)}

    @app.post("/providers/{provider_id}/config", dependencies=[Depends(require_auth)])
    def update_single_provider_config(
        payload: ProviderSingleConfigRequest,
        provider_id: str = Path(..., min_length=1, max_length=32),
    ) -> dict[str, Any]:
        pid = provider_id.strip().casefold()
        if not _PROVIDER_RE.fullmatch(pid):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid provider id.",
            )
        if payload.api_key is not None:
            if _CONTROL_CHARS_RE.search(payload.api_key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="api_key contains disallowed control characters.",
                )
            if _is_masked_secret(payload.api_key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please enter a full API key, not a masked placeholder.",
                )

        with providers_lock:
            existing = runtime_providers.get(pid)
            if (
                existing is not None
                and "base_url" in payload.model_fields_set
                and not payload.clear_api_key
            ):
                old_base_url = (existing.get("base_url") or "").strip() or None
                new_base_url = (payload.base_url or "").strip() or None
                if new_base_url != old_base_url and not (
                    payload.api_key and payload.api_key.strip()
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Changing base_url requires re-entering api_key.",
                    )

            if existing is None:
                default_kind = pid if pid in _PROVIDER_DEFAULT_MODELS else "openai-compatible"
                entry: dict[str, Any] = {
                    "id": pid,
                    "label": payload.label or pid,
                    "kind": (payload.kind or default_kind).casefold(),
                    "api_key": None,
                    "base_url": None,
                    "models": list(_PROVIDER_DEFAULT_MODELS.get(pid, [])),
                    "enabled": True,
                }
                runtime_providers[pid] = entry
            else:
                entry = existing

            if payload.label is not None:
                entry["label"] = payload.label
            if payload.kind is not None:
                entry["kind"] = payload.kind.strip().casefold()
            if "base_url" in payload.model_fields_set:
                entry["base_url"] = payload.base_url
            if payload.models is not None:
                entry["models"] = list(payload.models)
            if payload.enabled is not None:
                entry["enabled"] = payload.enabled

            if payload.clear_api_key:
                delete_provider_api_key(pid)
                entry["api_key"] = None
                env_key = _PROVIDER_ENV_KEYS.get(pid)
                if env_key:
                    os.environ.pop(env_key, None)
            elif payload.api_key is not None and payload.api_key.strip():
                cleaned_key = payload.api_key.strip()
                set_provider_api_key(pid, cleaned_key)
                entry["api_key"] = cleaned_key
                env_key = _PROVIDER_ENV_KEYS.get(pid)
                if env_key:
                    os.environ[env_key] = cleaned_key

            return {"providers": _public_provider_catalog(runtime_providers)}

    @app.post("/providers/{provider_id}/test", dependencies=[Depends(require_auth)])
    def test_provider_connection(
        provider_id: str = Path(..., min_length=1, max_length=32),
        payload: ProviderTestRequest | None = None,
    ) -> dict[str, Any]:
        pid = provider_id.strip().casefold()
        if not _PROVIDER_RE.fullmatch(pid):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid provider id.",
            )
        if payload and payload.api_key is not None:
            if _CONTROL_CHARS_RE.search(payload.api_key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="api_key contains disallowed control characters.",
                )
            if _is_masked_secret(payload.api_key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please enter a full API key, not a masked placeholder.",
                )

        with providers_lock:
            entry = runtime_providers.get(pid)
            if entry is None and pid not in _PROVIDER_DEFAULT_MODELS:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unknown provider: {pid}",
                )
            kind = str((entry or {}).get("kind") or pid).casefold()
            effective_base_url = (
                payload.base_url
                if payload and payload.base_url
                else (entry or {}).get("base_url")
            )
            effective_key = (
                payload.api_key.strip()
                if payload and payload.api_key and payload.api_key.strip()
                else _resolve_provider_api_key(pid, entry)
            )

        if not effective_key and not (kind == "openai-compatible" and effective_base_url):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No API key configured for provider '{pid}'.",
            )

        ok, message = _test_provider_connection(
            pid,
            kind=kind,
            api_key=effective_key,
            base_url=effective_base_url,
        )
        return {"ok": ok, "message": message}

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
        with providers_lock:
            providers_snapshot = {k: dict(v) for k, v in runtime_providers.items()}

        if payload.provider is not None:
            router = _build_router_from_store(
                providers_snapshot,
                default_provider=payload.provider,
                selected_model=payload.model,
            )
            try:
                router.get(payload.provider)
            except KeyError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

        task_id = f"task-{uuid.uuid4().hex[:8]}"
        record = _TaskRecord(task_id=task_id, instruction=payload.instruction)
        with tasks_lock:
            tasks[task_id] = record

        worker = threading.Thread(
            target=_run_task_worker,
            args=(record, payload, short_term_memory, providers_snapshot),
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
