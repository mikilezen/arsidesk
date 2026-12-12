"""Trace recording for ArsiDesk actions, approvals, and verification outcomes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from arsidesk.trace.redact import redact_dict


def build_trace_event(
    *,
    task_id: str,
    step: int,
    action: dict[str, Any],
    risk: dict[str, Any],
    policy_decision: dict[str, Any],
    verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return redact_dict({
        "task_id": task_id,
        "step": step,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "action": action,
        "risk": risk,
        "policy_decision": policy_decision,
        "verification": verification,
    })
