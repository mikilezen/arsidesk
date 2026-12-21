"""Tests for the ArsiDesk FastAPI server, CORS, and bearer-token authentication."""

from __future__ import annotations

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
    assert "nvidia" in ids
    nvidia_entry = next(p for p in providers if p["id"] == "nvidia")
    assert nvidia_entry["installedByDefault"] is False
    assert nvidia_entry["models"] == []
    gemini_entry = next(p for p in providers if p["id"] == "gemini")
    assert gemini_entry["installedByDefault"] is True
    assert gemini_entry["models"] == ["gemini-4-live"]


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

    # Missing API key returns 400 immediately instead of failing in background worker
    missing_key = client.post(
        "/tasks",
        headers=headers,
        json={"instruction": "open word", "provider": "nvidia"},
    )
    assert missing_key.status_code == 400
    assert "NVIDIA_API_KEY" in missing_key.json()["detail"]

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
