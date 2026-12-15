"""Redaction helpers so secrets and passwords are never recorded in Trace."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEYS = frozenset({"password", "secret", "token", "api_key", "authorization", "credential"})

_KEY_VALUE_SECRET_RE = re.compile(
    r"(?i)\b(password|secret|token|api_key|authorization|credential)\b(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\b(Bearer\s+)\S+")
_TOKEN_PREFIX_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def redact_text(text: str) -> str:
    """Redact inline secret assignments and bearer/API tokens from free-form text."""
    redacted = _KEY_VALUE_SECRET_RE.sub(r"\1\2[REDACTED]", text)
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", redacted)
    return _TOKEN_PREFIX_RE.sub("[REDACTED]", redacted)


def redact_dict(data: Any) -> Any:
    if isinstance(data, dict):
        return {
            key: ("[REDACTED]" if str(key).casefold() in _SENSITIVE_KEYS else redact_dict(val))
            for key, val in data.items()
        }
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    if isinstance(data, str):
        return redact_text(data)
    return data
