"""Tests for the ArsiDesk FastAPI server, CORS, and bearer-token authentication."""

from __future__ import annotations

from typing import Self

from arsidesk.server import create_app
from fastapi.testclient import TestClient


def test_health_is_public() -> None:
    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_tasks_require_bearer_token() -> None:
    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)

    missing = client.post("/tasks", json={"instruction": "open word"})
    assert missing.status_code == 401

    wrong = client.post(
        "/tasks",
        headers={"Authorization": "Bearer wrong-token"},
        json={"instruction": "open word"},
    )
    assert wrong.status_code == 401


def test_cors_allows_configured_origin_and_blocks_unknown() -> None:
    app = create_app(
        auth_token="test-secret-token",
        cors_origins=["http://localhost:5173"],
    )
    client = TestClient(app)

    allowed = client.options(
        "/tasks",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.options(
        "/tasks",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_providers_endpoint_requires_auth_and_returns_models() -> None:
    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)

    assert client.get("/providers").status_code == 401
    resp = client.get(
        "/providers",
        headers={"Authorization": "Bearer test-secret-token"},
    )
    assert resp.status_code == 200
    providers = resp.json()["providers"]
    ids = [p["id"] for p in providers]
    assert "groq" in ids
    assert "gemini" in ids
    assert "openai" in ids
    assert "openrouter" in ids
    gemini_entry = next(p for p in providers if p["id"] == "gemini")
    assert "gemini-4-hydrogen" in gemini_entry["models"]


def test_providers_config_update_and_secret_non_disclosure() -> None:
    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    assert client.post("/providers/config", json={"providers": []}).status_code == 401

    resp = client.post(
        "/providers/config",
        headers=headers,
        json={
            "providers": [
                {
                    "id": "openai",
                    "label": "OpenAI",
                    "kind": "openai",
                    "api_key": "sk-test-1234",
                    "models": ["gpt-4.1-mini"],
                    "enabled": True,
                },
                {
                    "id": "deepseek",
                    "label": "DeepSeek",
                    "kind": "openai-compatible",
                    "api_key": "ds-test-5678",
                    "base_url": "https://api.deepseek.com/v1",
                    "models": ["deepseek-chat"],
                    "enabled": True,
                },
            ]
        },
    )
    assert resp.status_code == 200
    assert "sk-test-1234" not in resp.text
    assert "ds-test-5678" not in resp.text

    listed = client.get("/providers", headers=headers).json()["providers"]
    by_id = {p["id"]: p for p in listed}
    assert by_id["openai"]["configured"] is True
    assert by_id["deepseek"]["configured"] is True
    assert by_id["deepseek"]["base_url"] == "https://api.deepseek.com/v1"
    assert "api_key" not in by_id["openai"]
    assert "api_key" not in by_id["deepseek"]


def test_input_validation_rejects_control_chars_and_invalid_models() -> None:
    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    bad_ctrl = client.post(
        "/tasks",
        headers=headers,
        json={"instruction": "open word\x00rm -rf"},
    )
    assert bad_ctrl.status_code == 422

    bad_model = client.post(
        "/tasks",
        headers=headers,
        json={"instruction": "open word", "provider": "gemini", "model": "bad model; ls"},
    )
    assert bad_model.status_code == 422

    bad_provider = client.post(
        "/tasks",
        headers=headers,
        json={"instruction": "open word", "provider": "unknownprovider"},
    )
    assert bad_provider.status_code == 400

    bad_task_id = client.get("/tasks/bad$id!", headers=headers)
    assert bad_task_id.status_code == 422

    assert client.get("/tasks").status_code == 401
    list_resp = client.get("/tasks", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json() == []


def test_short_term_memory_endpoints_and_redaction() -> None:
    from arsidesk.memory.short_term import ShortTermMemory

    mem = ShortTermMemory(max_items=2)
    mem.add(task_id="t1", instruction="open telegram", status="completed", summary="Opened")
    mem.add(task_id="t2", instruction="use api_key=sk-secret123", status="completed")
    ctx = mem.format_context()
    assert "open telegram" in ctx
    assert "sk-secret123" not in ctx

    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    assert client.get("/memory/short-term").status_code == 401
    resp = client.get("/memory/short-term", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"entries": []}

    cleared = client.delete("/memory/short-term", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json() == {"status": "cleared"}


def test_single_provider_config_saves_masks_clears_and_protects_base_url_change(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(tmp_path / "secrets.json"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    # Auth required
    assert client.post("/providers/openai/config", json={"api_key": "sk-test-1234"}).status_code == 401

    # Masked placeholder rejected
    masked_resp = client.post(
        "/providers/openai/config",
        headers=headers,
        json={"api_key": "sk-p••••abcd"},
    )
    assert masked_resp.status_code == 400

    # Save new API key and models
    save_resp = client.post(
        "/providers/openai/config",
        headers=headers,
        json={
            "api_key": "sk-proj-secret9876",
            "models": ["gpt-4.1", "gpt-4.1-mini"],
        },
    )
    assert save_resp.status_code == 200
    assert "sk-proj-secret9876" not in save_resp.text

    listed = client.get("/providers", headers=headers).json()["providers"]
    openai_entry = next(p for p in listed if p["id"] == "openai")
    assert openai_entry["configured"] is True
    assert openai_entry["api_key_hint"] is not None
    assert "••••" in openai_entry["api_key_hint"]
    assert "sk-proj-secret9876" not in str(openai_entry)
    assert openai_entry["models"] == ["gpt-4.1", "gpt-4.1-mini"]

    # Changing base_url on an existing provider requires re-entering api_key
    bad_url_change = client.post(
        "/providers/openai/config",
        headers=headers,
        json={"base_url": "https://evil.example.com/v1"},
    )
    assert bad_url_change.status_code == 400

    # Changing base_url WITH api_key succeeds
    ok_url_change = client.post(
        "/providers/openai/config",
        headers=headers,
        json={
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-new-key-5555",
        },
    )
    assert ok_url_change.status_code == 200
    assert "sk-new-key-5555" not in ok_url_change.text
    updated_openai = next(p for p in ok_url_change.json()["providers"] if p["id"] == "openai")
    assert updated_openai["base_url"] == "https://api.example.com/v1"
    assert updated_openai["configured"] is True

    # Clear API key
    clear_resp = client.post(
        "/providers/openai/config",
        headers=headers,
        json={"clear_api_key": True, "base_url": None},
    )
    assert clear_resp.status_code == 200
    cleared_openai = next(p for p in clear_resp.json()["providers"] if p["id"] == "openai")
    assert cleared_openai["configured"] is False
    assert cleared_openai["api_key_hint"] is None


def test_provider_test_endpoint_validation_and_zero_token_check(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(tmp_path / "secrets.json"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    assert client.post("/providers/openai/test").status_code == 401

    # Masked placeholder rejected
    masked = client.post(
        "/providers/openai/test",
        headers=headers,
        json={"api_key": "sk-p••••1234"},
    )
    assert masked.status_code == 400

    # Missing key rejected
    missing = client.post("/providers/openai/test", headers=headers, json={})
    assert missing.status_code == 400

    # Mock lightweight models list test
    called: dict[str, object] = {}

    def fake_test(
        provider_id: str,
        *,
        kind: str,
        api_key: str | None,
        base_url: str | None,
    ) -> tuple[bool, str]:
        called["provider_id"] = provider_id
        called["kind"] = kind
        called["api_key"] = api_key
        called["base_url"] = base_url
        return True, f"Connected to {provider_id} successfully."

    monkeypatch.setattr("arsidesk.server._test_provider_connection", fake_test)

    ok_resp = client.post(
        "/providers/openai/test",
        headers=headers,
        json={"api_key": "sk-live-test-9999"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"ok": True, "message": "Connected to openai successfully."}
    assert called == {
        "provider_id": "openai",
        "kind": "openai",
        "api_key": "sk-live-test-9999",
        "base_url": None,
    }


def test_anthropic_compatible_provider_config_and_test(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("ARSIDESK_SECRETS_PATH", str(tmp_path / "secrets.json"))

    app = create_app(auth_token="test-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-token"}

    cfg_resp = client.post(
        "/providers/claude-custom/config",
        headers=headers,
        json={
            "label": "Anthropic Custom",
            "kind": "anthropic",
            "api_key": "sk-ant-test-1234",
            "models": ["claude-sonnet-4-20250514"],
        },
    )
    assert cfg_resp.status_code == 200
    assert "sk-ant-test-1234" not in cfg_resp.text
    entry = next(p for p in cfg_resp.json()["providers"] if p["id"] == "claude-custom")
    assert entry["kind"] == "anthropic"
    assert entry["configured"] is True
    assert entry["api_key_hint"] is not None

    seen: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

    class FakeHttpxClient:
        def __init__(self, *, timeout: float) -> None:
            seen["timeout"] = timeout

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def get(self, url: str, *, headers: dict[str, str]) -> FakeResponse:
            seen["url"] = url
            seen["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr("httpx.Client", FakeHttpxClient)

    test_resp = client.post("/providers/claude-custom/test", headers=headers, json={})
    assert test_resp.status_code == 200
    assert test_resp.json() == {
        "ok": True,
        "message": "Connected to claude-custom successfully.",
    }
    assert seen["url"] == "https://api.anthropic.com/v1/models"
    assert seen["headers"] == {
        "x-api-key": "sk-ant-test-1234",
        "anthropic-version": "2023-06-01",
    }
