"""Redaction helpers so secrets and passwords are never recorded in Trace."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEYS = frozenset({"password", "secret", "token", "api_key", "authorization", "credential"})
_INLINE_SECRET_RE = re.compile(
    r"(?i)\b(password|secret|token|api_key|authorization|credential)\s*([:=])\s*([^\s,;]+)"
)
_SK_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{6,}\b")


def _redact_str(value: str) -> str:
    redacted = _INLINE_SECRET_RE.sub(r"\1\2[REDACTED]", value)
    return _SK_TOKEN_RE.sub("[REDACTED]", redacted)


def redact_dict(data: Any) -> Any:
    if isinstance(data, dict):
        return {
            key: ("[REDACTED]" if str(key).casefold() in _SENSITIVE_KEYS else redact_dict(val))
            for key, val in data.items()
        }
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    if isinstance(data, str):
        return _redact_str(data)
    return data
