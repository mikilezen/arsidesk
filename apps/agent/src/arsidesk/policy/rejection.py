"""Rejection tracking so user-rejected actions cannot be retried via another tool or route."""

from __future__ import annotations

from collections.abc import Iterable

from arsidesk.agent.schemas import ProposedAction


class RejectionStore:
    """Tracks rejected action signatures for the current task."""

    def __init__(self, initial: Iterable[str] = ()) -> None:
        self._rejected: set[str] = set(initial)

    def record_rejection(self, action: ProposedAction) -> str:
        sig = action.signature()
        self._rejected.add(sig)
        return sig

    def is_rejected(self, action: ProposedAction) -> bool:
        return action.signature() in self._rejected

    def signatures(self) -> list[str]:
        return sorted(self._rejected)
