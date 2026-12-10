"""Short-term session memory for recent ArsiDesk tasks."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
from typing import Any, Deque, Dict, List

from arsidesk.trace.redact import redact_dict


@dataclass
class ShortTermEntry:
    """Compact, redacted summary of a recent task in the current session."""

    task_id: str
    instruction: str
    status: str
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "instruction": self.instruction,
            "status": self.status,
            "summary": self.summary,
        }


class ShortTermMemory:
    """Thread-safe bounded sliding window of recent session task outcomes."""

    def __init__(self, max_items: int = 10) -> None:
        self._entries: Deque[ShortTermEntry] = deque(maxlen=max(1, max_items))
        self._lock = threading.Lock()

    def add(
        self,
        *,
        task_id: str,
        instruction: str,
        status: str,
        summary: str = "",
    ) -> None:
        redacted = redact_dict({
            "task_id": task_id,
            "instruction": instruction,
            "status": status,
            "summary": summary,
        })
        entry = ShortTermEntry(
            task_id=str(redacted.get("task_id", task_id)),
            instruction=str(redacted.get("instruction", "")),
            status=str(redacted.get("status", status)),
            summary=str(redacted.get("summary", "")),
        )
        with self._lock:
            self._entries.append(entry)

    def list_entries(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [entry.to_dict() for entry in self._entries]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def format_context(self, limit: int = 5) -> str:
        with self._lock:
            recent = list(self._entries)[-max(1, limit) :]
        if not recent:
            return ""
        lines: List[str] = []
        for item in recent:
            detail = f" -> {item.summary}" if item.summary else ""
            lines.append(f"- [{item.status}] {item.instruction}{detail}")
        return "\n".join(lines)
