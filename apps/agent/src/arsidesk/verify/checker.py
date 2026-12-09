"""Result verification for executed desktop actions."""

from __future__ import annotations

from typing import Any, Dict

from arsidesk.agent.schemas import ProposedAction, VerificationResult


def verify_execution(
    action: ProposedAction,
    execution_result: Dict[str, Any],
) -> VerificationResult:
    """Verify whether the executed action succeeded based on tool output."""
    if not isinstance(execution_result, dict):
        return VerificationResult(
            verified=False,
            details="Execution returned non-dict result.",
            needs_replan=True,
        )
    if execution_result.get("isError"):
        content = execution_result.get("structuredContent", {})
        return VerificationResult(
            verified=False,
            details=str(content.get("error") or content.get("message") or "Tool error"),
            needs_replan=True,
        )
    payload = execution_result.get("structuredContent", execution_result)
    stage = payload.get("stage", {}) if isinstance(payload, dict) else {}
    status = stage.get("status", "ok")
    if status in {"failed", "error"}:
        return VerificationResult(
            verified=False,
            details=f"Action {action.operation} reported status={status}.",
            needs_replan=True,
        )
    return VerificationResult(
        verified=True,
        details=f"Verified {action.operation} on {action.app}.",
        needs_replan=False,
    )
