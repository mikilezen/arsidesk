"""Outgoing LLM payload guardrail: strips code, files, screenshots, and PII."""

from __future__ import annotations

import re
from typing import Any

from arsidesk.guardrail.pii import mask_pii

MAX_LLM_PAYLOAD_CHARS = 32_000

_BLOCKED_KEYS = frozenset({
    "screenshot",
    "screenshot_base64",
    "image",
    "image_base64",
    "image_url",
    "source_code",
    "code",
    "file_content",
    "file_contents",
    "raw_file",
    "raw_text",
    "html",
    "dom",
    "env",
    "environ",
    "environment",
    "cookies",
    "headers",
    "authorization",
    "api_key",
    "apikey",
    "secret",
    "password",
    "passwd",
    "token",
    "private_key",
    "credentials",
})

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_TRACEBACK_RE = re.compile(
    r"Traceback \(most recent call last\):[\s\S]*?(?=\n\S|\Z)",
    re.MULTILINE,
)
_CODE_LINE_RE = re.compile(
    r"(?m)^[ \t]*(?:import\s+\w+|from\s+[\w.]+\s+import\s+|def\s+\w+\s*\(|"
    r"class\s+\w+[\s(:]|function\s+\w+\s*\(|(?:const|let|var|export)\s+\w+\s*=|"
    r"SELECT\s+.+\s+FROM\s+).+$"
)
_SENSITIVE_FILE_PATH_RE = re.compile(
    r"(?i)(?:[A-Z]:[/\\]|[/\\])?[^\s\"'<>|]+?\."
    r"(?:py|ts|tsx|js|jsx|env|pem|key|p12|pfx|crt|sqlite|db|pyc|ps1|sh|bat|toml|yaml|yml)\b"
)


def strip_code_and_file_leaks(text: str) -> str:
    """Remove source code blocks, stack traces, and source/secret file paths."""
    if not text:
        return text
    cleaned = _FENCED_CODE_RE.sub("[REDACTED_CODE_BLOCK]", text)
    cleaned = _TRACEBACK_RE.sub("[REDACTED_STACKTRACE]", cleaned)
    cleaned = _CODE_LINE_RE.sub("[REDACTED_CODE]", cleaned)
    cleaned = _SENSITIVE_FILE_PATH_RE.sub("[REDACTED_FILE_PATH]", cleaned)
    return cleaned


def sanitize_text_for_llm(text: str) -> str:
    """Apply leak-prevention and PII masking to free-form text sent to any LLM."""
    return mask_pii(strip_code_and_file_leaks(text))


def sanitize_value_for_llm(value: Any) -> Any:
    """Recursively sanitize dicts, lists, and strings before sending to an LLM."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, val in value.items():
            key_str = str(key)
            if key_str.casefold() in _BLOCKED_KEYS:
                continue
            sanitized[key_str] = sanitize_value_for_llm(val)
        return sanitized
    if isinstance(value, list):
        return [sanitize_value_for_llm(item) for item in value]
    if isinstance(value, str):
        return sanitize_text_for_llm(value)
    return value
