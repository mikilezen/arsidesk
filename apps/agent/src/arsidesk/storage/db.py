"""Local SQLite persistence for ArsiDesk traces and editable personal memory."""

from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


class LocalStore:
    """SQLite-backed local storage for task traces and personal memory."""

    def __init__(self, db_path: Path | str = "arsidesk.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS personal_memory (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    task_id TEXT PRIMARY KEY,
                    instruction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    events_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def set_memory(self, key: str, value: Any) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(value, ensure_ascii=True, default=str)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO personal_memory (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
                """,
                (key, payload, now),
            )

    def get_memory(self, key: str, default: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value_json FROM personal_memory WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return default
        return json.loads(row[0])

    def delete_memory(self, key: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM personal_memory WHERE key = ?", (key,))
            return cur.rowcount > 0

    def all_memory(self) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value_json FROM personal_memory ORDER BY key"
            ).fetchall()
        return {key: json.loads(val) for key, val in rows}

    def save_trace(
        self,
        *,
        task_id: str,
        instruction: str,
        status: str,
        events: List[Dict[str, Any]],
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(events, ensure_ascii=True, default=str)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO traces (task_id, instruction, status, events_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    instruction = excluded.instruction,
                    status = excluded.status,
                    events_json = excluded.events_json,
                    updated_at = excluded.updated_at
                """,
                (task_id, instruction, status, payload, now),
            )

    def get_trace(self, task_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT task_id, instruction, status, events_json, updated_at FROM traces WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "task_id": row[0],
            "instruction": row[1],
            "status": row[2],
            "events": json.loads(row[3]),
            "updated_at": row[4],
        }

    def list_traces(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT task_id, instruction, status, updated_at FROM traces ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "task_id": r[0],
                "instruction": r[1],
                "status": r[2],
                "updated_at": r[3],
            }
            for r in rows
        ]
