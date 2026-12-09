"""Result verification for executed desktop actions."""

from __future__ import annotations

from typing import Any, Dict, Optional

from arsidesk.agent.schemas import ProposedAction, VerificationResult

_UI_MUTATING_OPERATIONS = frozenset({
    "click",
    "double_click",
    "right_click",
    "type",
    "key",
    "select_option",
    "toggle",
    "scroll",
    "open_app",
})


def _summarize_state_delta(
    pre_obs: Optional[Dict[str, Any]],
    post_obs: Optional[Dict[str, Any]],
) -> str:
    """Summarize visible UI/document changes between pre and post observations."""
    if not isinstance(pre_obs, dict) or not isinstance(post_obs, dict):
        return ""
    changes = []
    pre_ui = pre_obs.get("ui") or {}
    post_ui = post_obs.get("ui") or {}
    pre_win = (pre_ui.get("window") or {}).get("name")
    post_win = (post_ui.get("window") or {}).get("name")
    if pre_win != post_win and post_win:
        changes.append(f"window={post_win!r}")
    pre_focus = (pre_ui.get("focused") or {}).get("name")
    post_focus = (post_ui.get("focused") or {}).get("name")
    if pre_focus != post_focus and post_focus:
        changes.append(f"focused={post_focus!r}")
    if pre_obs.get("document") != post_obs.get("document") and post_obs.get("document") is not None:
        changes.append("document_updated=True")
    return ", ".join(changes)


def verify_execution(
    action: ProposedAction,
    execution_result: Dict[str, Any],
    *,
    pre_observation_id: Optional[str] = None,
    pre_observation: Optional[Dict[str, Any]] = None,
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
            details=str(content.get("message") or content.get("error") or "Tool error"),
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
    post_observation_id = payload.get("observation_id") if isinstance(payload, dict) else None
    post_observation = payload.get("current_state") if isinstance(payload, dict) else None
    if (
        pre_observation_id
        and post_observation_id
        and pre_observation_id == post_observation_id
        and action.operation.casefold() in _UI_MUTATING_OPERATIONS
    ):
        return VerificationResult(
            verified=False,
            details=f"UI state did not change after {action.operation} on {action.app}; try a different action or focus target.",
            needs_replan=True,
        )
    delta = _summarize_state_delta(pre_observation, post_observation)
    detail = f"Verified {action.operation} on {action.app}."
    if delta:
        detail = f"{detail} Changes: {delta}."
    return VerificationResult(
        verified=True,
        details=detail,
        needs_replan=False,
    )
