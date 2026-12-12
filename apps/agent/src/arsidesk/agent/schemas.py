"""Structured data schemas for the ArsiDesk LangGraph agent."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, TypedDict

try:
    from pydantic import BaseModel, Field
except ImportError:  # pragma: no cover - fallback when pydantic is not installed
    class BaseModel:  # type: ignore[no-redef]
        def __init__(self, **data: Any) -> None:
            for key, value in data.items():
                setattr(self, key, value)

        def model_dump(self) -> dict[str, Any]:
            return dict(self.__dict__)

        @classmethod
        def model_validate(cls, data: dict[str, Any]) -> BaseModel:
            return cls(**data)

    def Field(default: Any = None, default_factory: Any = None, **_kwargs: Any) -> Any:  # type: ignore[misc]
        return default_factory() if default_factory is not None else default


class ActionCategory(str, Enum):
    READ = "read"
    CREATE = "create"
    EDIT = "edit"
    MOVE_RENAME = "move_rename"
    REPLACE_DELETE = "replace_delete"
    EXTERNAL_SEND = "external_send"
    CONTROL = "control"


class ProposedAction(BaseModel):
    """Structured action proposed by the task planner before classification and policy checks."""

    app: str = "generic"
    operation: str = "checkpoint"
    target: Any | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    thought: str = ""
    reason: str = ""
    expected_outcome: str = ""
    source_path: str | None = None
    destination_path: str | None = None
    recipient: str | None = None
    file_path: str | None = None
    done: bool = False

    def signature(self) -> str:
        """Canonical signature used to block equivalent retries after rejection."""
        return (
            f"{self.app.casefold()}:{self.operation.casefold()}:"
            f"{self.target!r}:{self.source_path!r}:{self.destination_path!r}:"
            f"{self.recipient!r}:{self.file_path!r}"
        )


class RiskAssessment(BaseModel):
    category: ActionCategory = ActionCategory.CONTROL
    risk_score: float = 0.0
    signals: list[str] = Field(default_factory=list)


class PolicyDecision(BaseModel):
    decision: Literal["allow", "require_approval", "deny"] = "deny"
    reason: str = ""
    approval_prompt: str | None = None


class VerificationResult(BaseModel):
    verified: bool = False
    details: str = ""
    needs_replan: bool = False


class AgentState(TypedDict, total=False):
    """LangGraph state shared across observe, plan, classify, policy, execute, verify, and trace."""

    task_id: str
    instruction: str
    authorized_scope: list[str]
    plan: list[str]
    short_term_memory: str
    available_actions: list[dict[str, Any]]
    current_step: int
    observation: dict[str, Any]
    observation_id: str | None
    proposed_action: dict[str, Any] | None
    risk: dict[str, Any] | None
    policy_decision: dict[str, Any] | None
    approval_response: bool | None
    rejected_signatures: list[str]
    execution_result: dict[str, Any] | None
    verification: dict[str, Any] | None
    trace_events: list[dict[str, Any]]
    status: str
    error: str | None
    iteration: int
    max_iterations: int
