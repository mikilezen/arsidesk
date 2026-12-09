"""Policy-checked replay of successful, verified ArsiDesk traces."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from arsidesk.agent.schemas import PolicyDecision, ProposedAction
from arsidesk.classifier.predict import classify_action
from arsidesk.executor.executor import ActionExecutor
from arsidesk.policy.engine import PolicyEngine
from arsidesk.policy.rejection import RejectionStore
from arsidesk.trace.recorder import build_trace_event
from arsidesk.verify.checker import verify_execution

ApprovalCallback = Callable[[ProposedAction, PolicyDecision], bool]


def is_replayable_trace(trace: Dict[str, Any]) -> bool:
    """Return True only when the trace completed and every step was verified."""
    if trace.get("status") != "completed":
        return False
    events = trace.get("events") or []
    if not events:
        return False
    return all(bool((event.get("verification") or {}).get("verified")) for event in events)


def replay_trace(
    trace: Dict[str, Any],
    *,
    executor: ActionExecutor,
    policy_engine: Optional[PolicyEngine] = None,
    approval_callback: Optional[ApprovalCallback] = None,
    replay_task_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Replay a successful verified trace, checking every action against current policy rules."""
    if not is_replayable_trace(trace):
        raise ValueError("Only successful, verified traces can be replayed.")

    engine = policy_engine or PolicyEngine()
    rejections = RejectionStore()
    task_id = replay_task_id or f"replay-{trace.get('task_id', 'trace')}"
    replayed_events: List[Dict[str, Any]] = []

    for idx, event in enumerate(trace["events"], start=1):
        action = ProposedAction.model_validate(event.get("action") or {})
        risk = classify_action(action)
        decision = engine.evaluate(action, risk, rejections=rejections)

        if decision.decision == "require_approval":
            approved = approval_callback(action, decision) if approval_callback else False
            if not approved:
                rejections.record_rejection(action)
                denied = PolicyDecision(
                    decision="deny",
                    reason="Replay action rejected by user.",
                    approval_prompt=decision.approval_prompt,
                )
                replayed_events.append(
                    build_trace_event(
                        task_id=task_id,
                        step=idx,
                        action=action.model_dump(),
                        risk=risk.model_dump(),
                        policy_decision=denied.model_dump(),
                    )
                )
                return {"task_id": task_id, "status": "rejected", "trace_events": replayed_events}
            decision = PolicyDecision(
                decision="allow",
                reason="Replay action approved by user.",
                approval_prompt=decision.approval_prompt,
            )
        elif decision.decision != "allow":
            replayed_events.append(
                build_trace_event(
                    task_id=task_id,
                    step=idx,
                    action=action.model_dump(),
                    risk=risk.model_dump(),
                    policy_decision=decision.model_dump(),
                )
            )
            return {
                "task_id": task_id,
                "status": "stopped",
                "error": decision.reason,
                "trace_events": replayed_events,
            }

        exec_result = executor.execute(action, decision)
        verification = verify_execution(action, exec_result)
        replayed_events.append(
            build_trace_event(
                task_id=task_id,
                step=idx,
                action=action.model_dump(),
                risk=risk.model_dump(),
                policy_decision=decision.model_dump(),
                verification=verification.model_dump(),
            )
        )
        if not verification.verified:
            return {
                "task_id": task_id,
                "status": "stopped",
                "error": verification.details,
                "trace_events": replayed_events,
            }

    return {"task_id": task_id, "status": "completed", "trace_events": replayed_events}
