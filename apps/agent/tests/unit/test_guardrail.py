"""Unit tests for the outgoing LLM guardrail (PII masking and code/file leak prevention)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from arsidesk.agent.planner import TaskPlanner
from arsidesk.guardrail import (
    mask_pii,
    sanitize_text_for_llm,
    sanitize_value_for_llm,
    strip_code_and_file_leaks,
)
from arsidesk.llm import (
    GeminiProvider,
    GroqProvider,
    LLMRouter,
    NvidiaProvider,
    OpenAIProvider,
)
from arsidesk.llm.base import build_planner_user_message


def test_mask_pii_masks_personal_data_and_secrets() -> None:
    raw = (
        "Email alice@example.com, phone +1-555-234-5678, SSN 123-45-6789, "
        "card 4111-1111-1111-1111, IP 192.168.1.42, "
        "key nvapi-abcdef1234567890, Bearer mysecrettoken123, "
        "password=supersecret, path C:\\Users\\alice\\Documents\\notes.docx"
    )
    masked = mask_pii(raw)
    assert "alice@example.com" not in masked
    assert "555-234-5678" not in masked
    assert "123-45-6789" not in masked
    assert "4111-1111-1111-1111" not in masked
    assert "192.168.1.42" not in masked
    assert "nvapi-abcdef1234567890" not in masked
    assert "mysecrettoken123" not in masked
    assert "supersecret" not in masked
    assert "alice" not in masked
    assert "[REDACTED_EMAIL]" in masked
    assert "[REDACTED_PHONE]" in masked
    assert "[REDACTED_SSN]" in masked
    assert "[REDACTED_CARD]" in masked
    assert "[REDACTED_IP]" in masked
    assert "[REDACTED_KEY]" in masked
    assert "C:\\Users\\[USER]\\Documents\\notes.docx" in masked


def test_strip_code_and_file_leaks() -> None:
    raw = (
        "Open Word and check ```python\nprint('secret')\n```\n"
        "from arsidesk.server import create_app\n"
        "File C:\\repo\\apps\\agent\\src\\arsidesk\\server.py and .env"
    )
    cleaned = strip_code_and_file_leaks(raw)
    assert "print('secret')" not in cleaned
    assert "create_app" not in cleaned
    assert "server.py" not in cleaned
    assert "[REDACTED_CODE_BLOCK]" in cleaned
    assert "[REDACTED_CODE]" in cleaned
    assert "[REDACTED_FILE_PATH]" in cleaned


def test_sanitize_value_strips_blocked_observation_keys() -> None:
    obs = {
        "ui": {"window": {"title": "Word - report.docx"}},
        "screenshot_base64": "iVBORw0KGgoAAAANSUhEUg==",
        "source_code": "def leak(): pass",
        "file_content": "TOP SECRET",
        "env": {"NVIDIA_API_KEY": "nvapi-secret123456"},
        "cookies": "session=xyz",
    }
    sanitized = sanitize_value_for_llm(obs)
    assert sanitized["ui"]["window"]["title"] == "Word - report.docx"
    assert "screenshot_base64" not in sanitized
    assert "source_code" not in sanitized
    assert "file_content" not in sanitized
    assert "env" not in sanitized
    assert "cookies" not in sanitized


def test_build_planner_user_message_sanitizes_all_fields() -> None:
    msg = build_planner_user_message(
        instruction="Send email to bob@corp.com with api_key=sk-1234567890",
        observation={
            "ui": {"window": {"title": "C:\\Users\\bob\\app.py"}},
            "screenshot": "base64data",
        },
        plan=["Read ```bash\ncat .env\n```"],
        trace_events=[{"step": 1, "action": {"reason": "Called 10.0.0.5"}}],
    )
    parsed = json.loads(msg)
    serialized = json.dumps(parsed)
    assert "bob@corp.com" not in serialized
    assert "sk-1234567890" not in serialized
    assert "app.py" not in serialized
    assert "screenshot" not in parsed["observation"]
    assert "cat .env" not in serialized
    assert "10.0.0.5" not in serialized


def test_task_planner_masks_short_term_memory_and_provider_payload() -> None:
    captured: dict[str, Any] = {}
    sample = json.dumps({
        "app": "word",
        "operation": "type",
        "target": None,
        "parameters": {"value": "Hi"},
        "reason": "Type Hi",
        "done": True,
    })

    class _FakeResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"choices": [{"message": {"content": sample}}]}

    class _FakeHttpClient:
        def post(self, url: str, **kwargs: Any):
            captured.update(kwargs)
            return _FakeResponse()

    nvidia = NvidiaProvider(api_key="nvapi-test", client=_FakeHttpClient(), stream=False)
    router = LLMRouter(
        providers={
            "nvidia": nvidia,
            "openai": OpenAIProvider(client=SimpleNamespace()),
            "groq": GroqProvider(client=SimpleNamespace()),
            "gemini": GeminiProvider(client=SimpleNamespace()),
        },
        default_provider="nvidia",
    )
    planner = TaskPlanner(router, provider_name="nvidia")
    planner.propose_next_action(
        instruction="Draft note for user@example.com",
        observation={"ui": {"window": {"title": "Word"}}, "file_content": "secret file"},
        plan=["Write note"],
        trace_events=[],
        short_term_memory="Previous user phone +1-555-999-8888 and ```py\nx=1\n```",
    )

    messages = captured["json"]["messages"]
    full_sent = json.dumps(messages)
    assert "user@example.com" not in full_sent
    assert "555-999-8888" not in full_sent
    assert "secret file" not in full_sent
    assert "x=1" not in full_sent
    assert "[REDACTED_EMAIL]" in full_sent
    assert "[REDACTED_PHONE]" in full_sent
    assert "[REDACTED_CODE_BLOCK]" in full_sent
