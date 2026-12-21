"""Action risk classifier. Categorizes proposed actions and estimates risk; never grants permission."""

from __future__ import annotations

from arsidesk.agent.schemas import ActionCategory, ProposedAction, RiskAssessment

_DELETE_OPS = {"delete", "remove", "replace", "overwrite"}
_SEND_OPS = {"send_email", "share", "send"}
_MOVE_OPS = {"move", "rename"}
_EDIT_OPS = {"type", "key", "select_option", "toggle", "click", "double_click", "drag"}
_READ_OPS = {"observe", "read", "assert", "verify", "checkpoint", "wait", "wait_for"}


def _is_outlook_send(action: ProposedAction) -> bool:
    if action.app.casefold() != "outlook":
        return False
    op = action.operation.casefold()
    params = action.parameters or {}
    if op == "key" and str(params.get("key", "")).casefold() == "ctrl+enter":
        return True
    if op == "click" and "send" in str(action.target or "").casefold():  # noqa: SIM103
        return True
    return False


def classify_action(action: ProposedAction) -> RiskAssessment:
    """Assign an ActionCategory and risk score [0.0, 1.0] to a proposed action."""
    op = action.operation.casefold()
    params = action.parameters or {}
    signals: list[str] = []

    op_tokens = set(op.split("_"))

    if op in _SEND_OPS or _is_outlook_send(action):
        signals.append("external_send_operation")
        return RiskAssessment(category=ActionCategory.EXTERNAL_SEND, risk_score=0.9, signals=signals)

    if op in _DELETE_OPS or (op_tokens & _DELETE_OPS) or params.get("replace_existing"):
        signals.append("destructive_or_replace")
        return RiskAssessment(category=ActionCategory.REPLACE_DELETE, risk_score=0.95, signals=signals)

    if op in _MOVE_OPS:
        signals.append("move_or_rename")
        return RiskAssessment(category=ActionCategory.MOVE_RENAME, risk_score=0.6, signals=signals)

    if op in _EDIT_OPS:
        signals.append("ui_or_document_edit")
        return RiskAssessment(category=ActionCategory.EDIT, risk_score=0.35, signals=signals)

    if op in _READ_OPS:
        signals.append("read_or_verify")
        return RiskAssessment(category=ActionCategory.READ, risk_score=0.1, signals=signals)

    signals.append("app_or_window_control")
    return RiskAssessment(category=ActionCategory.CONTROL, risk_score=0.2, signals=signals)
