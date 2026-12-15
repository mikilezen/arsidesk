"""Tests for per-user DPAPI secret storage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from arsidesk.storage import secrets as secrets_mod
from arsidesk.storage.secrets import (
    delete_provider_api_key,
    get_provider_api_key,
    mask_secret_hint,
    set_provider_api_key,
)


def test_secret_roundtrip_and_no_plaintext_on_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = tmp_path / "secrets.json"
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(store))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    raw_key = "sk-proj-super-secret-value-abcd"
    set_provider_api_key("OpenAI", raw_key)

    assert store.exists()
    raw_disk = store.read_text(encoding="utf-8")
    assert raw_key not in raw_disk

    parsed = json.loads(raw_disk)
    entry = parsed["entries"]["openai"]
    if sys.platform == "win32":
        assert entry["scheme"] == "dpapi"

    assert get_provider_api_key("openai") == raw_key
    assert delete_provider_api_key("openai") is True
    assert delete_provider_api_key("openai") is False
    assert get_provider_api_key("openai", env_fallback=False) is None


def test_env_var_fallback_and_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = tmp_path / "secrets.json"
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(store))
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env_fallback_1234")

    assert get_provider_api_key("groq") == "gsk_env_fallback_1234"
    assert get_provider_api_key("groq", env_fallback=False) is None

    set_provider_api_key("groq", "gsk_stored_override_5678")
    assert get_provider_api_key("groq") == "gsk_stored_override_5678"


def test_base64_fallback_when_dpapi_unavailable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = tmp_path / "secrets.json"
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(store))
    monkeypatch.setattr(secrets_mod, "_dpapi_available", lambda: False)

    set_provider_api_key("gemini", "AIzaSyFallbackSecret9999")
    parsed = json.loads(store.read_text(encoding="utf-8"))
    assert parsed["entries"]["gemini"]["scheme"] == "b64"
    assert "AIzaSyFallbackSecret9999" not in store.read_text(encoding="utf-8")
    assert get_provider_api_key("gemini") == "AIzaSyFallbackSecret9999"


def test_corrupt_store_handled_gracefully(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = tmp_path / "secrets.json"
    store.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(store))
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    assert get_provider_api_key("openrouter") is None
    assert delete_provider_api_key("openrouter") is False


def test_validation_rejects_empty_key_and_bad_provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(tmp_path / "secrets.json"))

    with pytest.raises(ValueError):
        set_provider_api_key("openai", "   ")
    with pytest.raises(ValueError):
        set_provider_api_key("../bad", "sk-1234567890")
    with pytest.raises(ValueError):
        get_provider_api_key("")


def test_mask_secret_hint() -> None:
    assert mask_secret_hint(None) is None
    assert mask_secret_hint("   ") is None
    assert mask_secret_hint("abcd") == "••••"
    assert mask_secret_hint("abcdef") == "a••••f"
    assert mask_secret_hint("1234567890") == "12••••90"
    assert mask_secret_hint("sk-proj-123456abcd") == "sk-p••••abcd"
