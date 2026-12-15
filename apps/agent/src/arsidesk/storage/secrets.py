"""Per-user secret storage for provider API keys.

Uses Windows DPAPI (``CryptProtectData`` / ``CryptUnprotectData``) on Windows
so keys are encrypted per-user at rest instead of stored as plaintext JSON.
Falls back to an ACL-restricted base64 envelope on non-Windows platforms or
when DPAPI is unavailable. Never logs or records raw secret values.
"""

from __future__ import annotations

import base64
import ctypes
import json
import logging
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_PROVIDER_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_LOCK = threading.Lock()
_STORE_VERSION = 1
_CRYPTPROTECT_UI_FORBIDDEN = 0x01

_PROVIDER_ENV_KEYS: dict[str, tuple[str, ...]] = {
    "groq": ("GROQ_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
}


def _normalize_provider(provider: str) -> str:
    if not isinstance(provider, str):
        raise TypeError("Provider name must be a string.")
    cleaned = provider.strip().casefold()
    if not _PROVIDER_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid provider name: {provider!r}")
    return cleaned


def _default_store_path() -> Path:
    override = os.getenv("ARSIDESK_SECRETS_PATH", "").strip()
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.getenv("LOCALAPPDATA", "").strip()
        root = Path(base) if base else (Path.home() / "AppData" / "Local")
        return root / "ArsiDesk" / "secrets.json"
    xdg = os.getenv("XDG_CONFIG_HOME", "").strip()
    root = Path(xdg) if xdg else (Path.home() / ".config")
    return root / "arsidesk" / "secrets.json"


def _resolve_store_path(store_path: Path | None) -> Path:
    return store_path if store_path is not None else _default_store_path()


def _dpapi_available() -> bool:
    return sys.platform == "win32" and hasattr(ctypes, "windll")


if sys.platform == "win32":
    from ctypes import wintypes

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]


def _dpapi_protect(plaintext: bytes) -> bytes:
    if not _dpapi_available():
        raise RuntimeError("Windows DPAPI is not available on this platform.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    buf = (ctypes.c_ubyte * len(plaintext)).from_buffer_copy(plaintext)
    data_in = _DATA_BLOB(len(plaintext), buf)
    data_out = _DATA_BLOB()

    ok = crypt32.CryptProtectData(
        ctypes.byref(data_in),
        "ArsiDesk Provider Secret",
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData)
    finally:
        if data_out.pbData:
            kernel32.LocalFree(data_out.pbData)


def _dpapi_unprotect(ciphertext: bytes) -> bytes:
    if not _dpapi_available():
        raise RuntimeError("Windows DPAPI is not available on this platform.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    buf = (ctypes.c_ubyte * len(ciphertext)).from_buffer_copy(ciphertext)
    data_in = _DATA_BLOB(len(ciphertext), buf)
    data_out = _DATA_BLOB()

    ok = crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData)
    finally:
        if data_out.pbData:
            kernel32.LocalFree(data_out.pbData)


def _encrypt_secret(api_key: str) -> dict[str, str]:
    raw = api_key.encode("utf-8")
    if _dpapi_available():
        try:
            protected = _dpapi_protect(raw)
            return {
                "scheme": "dpapi",
                "ciphertext": base64.b64encode(protected).decode("ascii"),
            }
        except OSError:
            logger.warning("DPAPI protection failed; falling back to restricted base64 encoding.")
    return {
        "scheme": "b64",
        "ciphertext": base64.b64encode(raw).decode("ascii"),
    }


def _decrypt_secret(entry: dict[str, Any]) -> str | None:
    scheme = entry.get("scheme")
    ciphertext_b64 = entry.get("ciphertext")
    if not isinstance(ciphertext_b64, str) or not ciphertext_b64:
        return None
    try:
        payload = base64.b64decode(ciphertext_b64.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        logger.warning("Ignoring malformed secret entry in secret store.")
        return None

    if scheme == "dpapi":
        if not _dpapi_available():
            logger.warning("Cannot decrypt DPAPI secret on non-Windows platform.")
            return None
        try:
            raw = _dpapi_unprotect(payload)
        except OSError:
            logger.warning("Failed to unprotect DPAPI secret entry.")
            return None
    elif scheme == "b64":
        raw = payload
    else:
        logger.warning("Ignoring secret entry with unknown encryption scheme.")
        return None

    try:
        value = raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        logger.warning("Ignoring secret entry with invalid UTF-8 payload.")
        return None
    return value or None


def _read_store(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Unable to read secret store; treating as empty.")
        return {}
    if not isinstance(data, dict):
        return {}
    entries = data.get("entries")
    if not isinstance(entries, dict):
        return {}
    return {
        str(k): dict(v)
        for k, v in entries.items()
        if isinstance(k, str) and isinstance(v, dict)
    }


def _write_store(path: Path, entries: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass

    payload = json.dumps({"version": _STORE_VERSION, "entries": entries}, indent=2)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".secrets-",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        if sys.platform != "win32":
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _env_fallback_for_provider(provider: str) -> str | None:
    env_names = _PROVIDER_ENV_KEYS.get(provider)
    if not env_names:
        normalized = re.sub(r"[^A-Z0-9]", "_", provider.upper())
        env_names = (f"{normalized}_API_KEY",)
    for name in env_names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return None


def set_provider_api_key(
    provider: str,
    api_key: str,
    *,
    store_path: Path | None = None,
) -> None:
    """Encrypt and store a provider API key for the current user."""
    normalized = _normalize_provider(provider)
    if not isinstance(api_key, str):
        raise TypeError("API key must be a string.")
    cleaned = api_key.strip()
    if not cleaned:
        raise ValueError("API key cannot be empty.")

    path = _resolve_store_path(store_path)
    encrypted = _encrypt_secret(cleaned)
    with _LOCK:
        entries = _read_store(path)
        entries[normalized] = encrypted
        _write_store(path, entries)


def get_provider_api_key(
    provider: str,
    *,
    env_fallback: bool = True,
    store_path: Path | None = None,
) -> str | None:
    """Return the stored provider API key, or fall back to environment variables."""
    normalized = _normalize_provider(provider)
    path = _resolve_store_path(store_path)
    with _LOCK:
        entries = _read_store(path)
        entry = entries.get(normalized)

    if entry is not None:
        decrypted = _decrypt_secret(entry)
        if decrypted:
            return decrypted

    if env_fallback:
        return _env_fallback_for_provider(normalized)
    return None


def delete_provider_api_key(
    provider: str,
    *,
    store_path: Path | None = None,
) -> bool:
    """Remove a stored provider API key. Returns True if an entry was removed."""
    normalized = _normalize_provider(provider)
    path = _resolve_store_path(store_path)
    with _LOCK:
        entries = _read_store(path)
        if normalized not in entries:
            return False
        del entries[normalized]
        _write_store(path, entries)
        return True


def mask_secret_hint(secret: str | None) -> str | None:
    """Return a non-reversible masked hint such as ``sk-p••••abcd``."""
    if not secret:
        return None
    cleaned = secret.strip()
    if not cleaned:
        return None
    if len(cleaned) < 5:
        return "••••"
    if len(cleaned) < 8:
        return f"{cleaned[:1]}••••{cleaned[-1:]}"
    if len(cleaned) < 12:
        return f"{cleaned[:2]}••••{cleaned[-2:]}"
    return f"{cleaned[:4]}••••{cleaned[-4:]}"
