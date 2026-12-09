"""Editable personal memory backed by LocalStore."""

from __future__ import annotations

from typing import Any, Dict, Optional

from arsidesk.storage.db import LocalStore


class PersonalMemory:
    """Manages editable user preferences and context stored locally in SQLite."""

    def __init__(self, store: Optional[LocalStore] = None) -> None:
        self.store = store or LocalStore()

    def get(self, key: str, default: Any = None) -> Any:
        return self.store.get_memory(key, default=default)

    def set(self, key: str, value: Any) -> None:
        self.store.set_memory(key, value)

    def delete(self, key: str) -> bool:
        return self.store.delete_memory(key)

    def as_dict(self) -> Dict[str, Any]:
        return self.store.all_memory()
