"""Redaction helpers so secrets and passwords are never recorded in Trace."""

from __future__ import annotations

from typing import Any, Dict

_SENSITIVE_KEYS = frozenset({"password", "secret", "token", "api_key", "authorization", "credential"})


def redact_dict(data: Any) -> Any:
    if isinstance(data, dict):
        return {
            key: ("[REDACTED]" if str(key).casefold() in _SENSITIVE_KEYS else redact_dict(val))
            for key, val in data.items()
        }
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    return data
