"""Unit tests for LLM providers (OpenAI, Gemini, Anthropic, Groq, OpenRouter) and router."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from typing import Any

from arsidesk.llm import (
    AnthropicProvider,
    GeminiProvider,
    GroqProvider,
    LLMRouter,
    OpenAIProvider,
    OpenRouterProvider,
)


def _sample_action_json() -> str:
    return json.dumps({
        "app": "word",
        "operation": "type",
        "target": None,
        "parameters": {"value": "Hello"},
        "reason": "Type greeting",
        "expected_outcome": "Greeting visible",
        "done": False,
    })


def test_openai_provider_structured_output() -> None:
    captured: dict[str, Any] = {}

    class _FakeCompletions:
        def create(self, **kwargs: Any):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=_sample_action_json()))]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
    provider = OpenAIProvider(client=fake_client)
    action = provider.propose_action(
        instruction="Type Hello",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert captured["response_format"] == {"type": "json_object"}
    assert action.operation == "type"


def test_gemini_provider_structured_output() -> None:
    captured: dict[str, Any] = {}

    class _FakeModels:
        def generate_content(self, **kwargs: Any):
            captured.update(kwargs)
            return SimpleNamespace(text=_sample_action_json())

    fake_client = SimpleNamespace(models=_FakeModels())
    provider = GeminiProvider(client=fake_client)
    action = provider.propose_action(
        instruction="Type Hello",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert "contents" in captured
    assert action.app == "word"


def test_gemini_provider_retries_transient_503() -> None:
    calls = 0

    class _TransientError(Exception):
        status_code = 503

    class _FakeModels:
        def generate_content(self, **kwargs: Any):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise _TransientError("503 UNAVAILABLE")
            return SimpleNamespace(text=_sample_action_json())

    fake_client = SimpleNamespace(models=_FakeModels())
    provider = GeminiProvider(client=fake_client, max_retries=2, retry_delay=0.0)
    action = provider.propose_action(
        instruction="Type Hello",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert calls == 2
    assert action.app == "word"


def test_anthropic_provider_messages_api() -> None:
    captured: dict[str, Any] = {}

    class _FakeResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"content": [{"type": "text", "text": _sample_action_json()}]}

    class _FakeHTTPClient:
        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> _FakeResponse:
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeResponse()

    provider = AnthropicProvider(
        api_key="sk-ant-test",
        base_url="https://api.anthropic.com",
        client=_FakeHTTPClient(),
    )
    action = provider.propose_action(
        instruction="Type Hello",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-ant-test"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    assert captured["json"]["system"] == "System"
    assert action.operation == "type"


def test_router_registers_builtin_providers_and_custom_openai_compatible() -> None:
    router = LLMRouter.with_defaults(default_provider="groq")
    assert isinstance(router.get("groq"), GroqProvider)
    assert isinstance(router.get("openai"), OpenAIProvider)
    assert isinstance(router.get("gemini"), GeminiProvider)
    assert isinstance(router.get("anthropic"), AnthropicProvider)
    assert isinstance(router.get("openrouter"), OpenRouterProvider)
    assert isinstance(router.get(), GroqProvider)

    custom = OpenAIProvider(
        model="custom-model",
        api_key="sk-custom",
        base_url="http://localhost:11434/v1",
    )
    router.register("local-ollama", custom)
    assert router.get("local-ollama") is custom


def test_providers_pass_explicit_api_key_and_base_url_to_sdk_clients(monkeypatch: Any) -> None:
    captured: dict[str, dict[str, Any]] = {}

    class _FakeOpenAI:
        def __init__(self, **kwargs: Any) -> None:
            captured[kwargs.get("base_url") or "openai"] = kwargs

    class _FakeGenAIClient:
        def __init__(self, **kwargs: Any) -> None:
            captured["gemini"] = kwargs

    class _FakeGroq:
        def __init__(self, **kwargs: Any) -> None:
            captured["groq"] = kwargs

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=_FakeOpenAI))
    monkeypatch.setitem(
        sys.modules,
        "google",
        SimpleNamespace(genai=SimpleNamespace(Client=_FakeGenAIClient)),
    )
    monkeypatch.setitem(
        sys.modules,
        "google.genai",
        SimpleNamespace(Client=_FakeGenAIClient),
    )
    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=_FakeGroq))

    _ = OpenAIProvider(api_key="sk-openai-test").client
    _ = OpenAIProvider(
        api_key="sk-compat-test",
        base_url="https://example.invalid/v1",
        model="compat-model",
    ).client
    _ = GeminiProvider(api_key="AIza-gemini-test").client
    _ = GroqProvider(api_key="gsk_groq_test").client

    assert captured["openai"]["api_key"] == "sk-openai-test"
    assert captured["https://example.invalid/v1"]["api_key"] == "sk-compat-test"
    assert captured["https://example.invalid/v1"]["base_url"] == "https://example.invalid/v1"
    assert captured["gemini"]["api_key"] == "AIza-gemini-test"
    assert captured["groq"]["api_key"] == "gsk_groq_test"


def test_router_with_defaults_loads_keys_from_secrets(monkeypatch: Any) -> None:
    keys = {
        "openai": "sk-secret-openai",
        "gemini": "AIza-secret-gemini",
        "anthropic": "sk-ant-secret",
        "groq": "gsk-secret-groq",
        "openrouter": "sk-or-secret-openrouter",
    }
    monkeypatch.setattr(
        "arsidesk.llm.router.get_provider_api_key",
        lambda provider: keys.get(provider),
    )

    router = LLMRouter.with_defaults(default_provider="openai")
    assert router.get("openai")._api_key == "sk-secret-openai"
    assert router.get("gemini")._api_key == "AIza-secret-gemini"
    assert router.get("anthropic")._api_key == "sk-ant-secret"
    assert router.get("groq")._api_key == "gsk-secret-groq"
    assert router.get("openrouter")._api_key == "sk-or-secret-openrouter"
