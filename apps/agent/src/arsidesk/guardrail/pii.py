"""PII and secret masking helpers for outgoing LLM payloads."""

from __future__ import annotations

import re

_SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api_key|apikey|authorization|credential|private_key)\b"
    r"(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}")
_API_KEY_PREFIX_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|nvapi-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|"
    r"AIza[0-9A-Za-z_-]{16,}|ghp_[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,}|"
    r"xox[bp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})\b"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CREDIT_CARD_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{2,4})[\s.-]\d{3,4}[\s.-]\d{4}(?!\d)"
)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_WIN_USER_PATH_RE = re.compile(r"(?i)([A-Z]:[/\\]Users[/\\])([^/\\\s\"']+)")


def mask_pii(text: str) -> str:
    """Mask PII, API keys, credentials, and OS usernames in text."""
    if not text:
        return text
    masked = _SENSITIVE_ASSIGNMENT_RE.sub(r"\1\2[REDACTED]", text)
    masked = _BEARER_RE.sub(r"\1[REDACTED]", masked)
    masked = _API_KEY_PREFIX_RE.sub("[REDACTED_KEY]", masked)
    masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", masked)
    masked = _SSN_RE.sub("[REDACTED_SSN]", masked)
    masked = _CREDIT_CARD_RE.sub("[REDACTED_CARD]", masked)
    masked = _PHONE_RE.sub("[REDACTED_PHONE]", masked)
    masked = _IPV4_RE.sub("[REDACTED_IP]", masked)
    masked = _WIN_USER_PATH_RE.sub(r"\1[USER]", masked)
    return masked
