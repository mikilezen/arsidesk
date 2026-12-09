"""Policy and rejection enforcement tests."""

from __future__ import annotations

from arsidesk.agent.schemas import ProposedAction
from arsidesk.classifier.predict import classify_action
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.policy.rejection import RejectionStore


def test_rejected_action_is_blocked_on_retry() -> None:
    action = ProposedAction(
        app="outlook",
        operation="click",
        target={"name": "Send", "role": "Button"},
        recipient="alice@example.com",
        file_path="report.docx",
    )
    risk = classify_action(action)
    engine = PolicyEngine()
    store = RejectionStore()

    first = engine.evaluate(action, risk, rejections=store)
    assert first.decision == "require_approval"
    assert "alice@example.com" in (first.approval_prompt or "")
    assert "report.docx" in (first.approval_prompt or "")

    store.record_rejection(action)
    retry = engine.evaluate(action, risk, rejections=store)
    assert retry.decision == "deny"


def test_replace_delete_disabled_by_default() -> None:
    action = ProposedAction(
        app="word",
        operation="type",
        parameters={"value": "new", "replace_existing": True},
    )
    risk = classify_action(action)
    decision = PolicyEngine(PolicyConfig(allow_replace_delete=False)).evaluate(action, risk)
    assert decision.decision == "deny"
