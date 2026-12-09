"""Structured data schemas for the ArsiDesk LangGraph agent."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional, TypedDict

try:
    from pydantic import BaseModel, Field
except ImportError:  # pragma: no cover - fallback when pydantic is not installed
    class BaseModel:  # type: ignore[no-redef]
        def __init__(self, **data: Any) -> None:
            for key, value in data.items():
                setattr(self, key, value)

        def model_dump(self) -> Dict[str, Any]:
            return dict(self.__dict__)

        @classmethod
        def model_validate(cls, data: Dict[str, Any]) -> "BaseModel":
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
    target: Optional[Any] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    thought: str = ""
    reason: str = ""
    expected_outcome: str = ""
    source_path: Optional[str] = None
    destination_path: Optional[str] = None
    recipient: Optional[str] = None
    file_path: Optional[str] = None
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
    signals: List[str] = Field(default_factory=list)


class PolicyDecision(BaseModel):
    decision: Literal["allow", "require_approval", "deny"] = "deny"
    reason: str = ""
    approval_prompt: Optional[str] = None


class VerificationResult(BaseModel):
    verified: bool = False
    details: str = ""
    needs_replan: bool = False


class AgentState(TypedDict, total=False):
    """LangGraph state shared across observe, plan, classify, policy, execute, verify, and trace."""

    task_id: str
    instruction: str
    authorized_scope: List[str]
    plan: List[str]
    available_actions: List[Dict[str, Any]]
    memory: Dict[str, Any]
    current_step: int
    observation: Dict[str, Any]
    observation_id: Optional[str]
    proposed_action: Optional[Dict[str, Any]]
    risk: Optional[Dict[str, Any]]
    policy_decision: Optional[Dict[str, Any]]
    approval_response: Optional[bool]
    rejected_signatures: List[str]
    execution_result: Optional[Dict[str, Any]]
    verification: Optional[Dict[str, Any]]
    trace_events: List[Dict[str, Any]]
    status: str
    error: Optional[str]
    iteration: int
    max_iterations: int
