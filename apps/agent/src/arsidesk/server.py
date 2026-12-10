"""FastAPI server for the ArsiDesk local agent runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hmac
import json
import logging
import os
import re
import secrets
import threading
import uuid
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import AgentState, PolicyDecision, ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.router import LLMRouter
from arsidesk.memory.short_term import ShortTermMemory
from arsidesk.policy.engine import PolicyConfig, PolicyEngine

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)

_DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "null",
]


def _load_cors_origins() -> List[str]:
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
    provider: Optional[str] = Field(default=None, max_length=32)
    model: Optional[str] = Field(default=None, max_length=128)
    fallback_providers: List[str] = Field(default_factory=list, max_length=5)
    authorized_scope: List[str] = Field(default_factory=list, max_length=50)
    plan: List[str] = Field(default_factory=list, max_length=50)
    max_iterations: int = Field(default=20, ge=1, le=100)
    allow_replace_delete: bool = False
    observe_timeout: float = Field(default=15.0, gt=0.0, le=120.0)
    enable_vision_fallback: bool = False
    llm_timeout: Optional[float] = Field(default=None, gt=0.0, le=300.0)

    @field_validator("instruction")
    @classmethod
    def validate_instruction(cls, v: str) -> str:
        return _validate_clean_text(v, field_name="instruction", max_length=4000)

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, v: Optional[str]) -> Optional[str]:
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
    def validate_model(cls, v: Optional[str]) -> Optional[str]:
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
    def validate_string_list(cls, items: List[str]) -> List[str]:
        return [
            _validate_clean_text(item, field_name="list item", max_length=512)
            for item in items
        ]


class ApprovalRequest(BaseModel):
    """User decision for a pending action approval."""

    approved: bool


class PendingApproval(BaseModel):
    """Details shown to the user when an action requires approval."""

    app: str
    operation: str
    target: Optional[Any] = None
    reason: str = ""
    approval_prompt: Optional[str] = None
    file_path: Optional[str] = None
    recipient: Optional[str] = None


class TaskStatusResponse(BaseModel):
    """Public status snapshot of a submitted agent task."""

    task_id: str
    status: str
    instruction: str
    created_at: str
    current_step: Optional[str] = None
    pending_approval: Optional[PendingApproval] = None
    trace_events: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = None


@dataclass
class _TaskRecord:
    task_id: str
    instruction: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: str = "queued"
    current_step: Optional[str] = "Starting task..."
    pending_approval: Optional[PendingApproval] = None
    trace_events: List[Dict[str, Any]] = field(default_factory=list)
    error: Optional[str] = None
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


def _load_provider_catalog() -> List[Dict[str, Any]]:
    raw_json = os.getenv("ARSIDESK_PROVIDERS_JSON", "").strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            logger.warning("Ignoring invalid ARSIDESK_PROVIDERS_JSON.")

    catalog: List[Dict[str, Any]] = []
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


def _run_task_worker(
    record: _TaskRecord,
    request: TaskCreateRequest,
    short_term_memory: ShortTermMemory,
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
        router = LLMRouter.with_defaults(default_provider=active_provider)
        router.get()

        if request.model:
            provider_key = router.default_provider.upper()
            os.environ[f"ARSIDESK_{provider_key}_MODEL"] = request.model

        def on_step(label: str, payload: Dict[str, Any]) -> None:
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
    auth_token: Optional[str] = None,
    cors_origins: Optional[List[str]] = None,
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

    tasks: Dict[str, _TaskRecord] = {}
    tasks_lock = threading.Lock()
    short_term_memory = ShortTermMemory(max_items=10)

    def require_auth(
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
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
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.get("/providers", dependencies=[Depends(require_auth)])
    def list_providers() -> Dict[str, Any]:
        return {"providers": _load_provider_catalog()}

    @app.get("/memory/short-term", dependencies=[Depends(require_auth)])
    def get_short_term_memory() -> Dict[str, Any]:
        return {"entries": short_term_memory.list_entries()}

    @app.delete("/memory/short-term", dependencies=[Depends(require_auth)])
    def clear_short_term_memory() -> Dict[str, str]:
        short_term_memory.clear()
        return {"status": "cleared"}

    @app.get(
        "/tasks",
        response_model=List[TaskStatusResponse],
        dependencies=[Depends(require_auth)],
    )
    def list_tasks() -> List[TaskStatusResponse]:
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

        task_id = f"task-{uuid.uuid4().hex[:8]}"
        record = _TaskRecord(task_id=task_id, instruction=payload.instruction)
        with tasks_lock:
            tasks[task_id] = record

        worker = threading.Thread(
            target=_run_task_worker,
            args=(record, payload, short_term_memory),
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
