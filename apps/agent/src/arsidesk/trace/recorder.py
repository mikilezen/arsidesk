"""Trace recording for ArsiDesk actions, approvals, and verification outcomes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from arsidesk.trace.redact import redact_dict


def build_trace_event(
    *,
    task_id: str,
    step: int,
    action: Dict[str, Any],
    risk: Dict[str, Any],
    policy_decision: Dict[str, Any],
    verification: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    return redact_dict({
        "task_id": task_id,
        "step": step,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "risk": risk,
        "policy_decision": policy_decision,
        "verification": verification,
    })
