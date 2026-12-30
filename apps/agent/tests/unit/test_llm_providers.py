"""Unit tests for Groq, OpenAI, and Gemini LLM providers and structured I/O."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from arsidesk.llm import (
    GeminiProvider,
    GroqProvider,
    LLMRouter,
    NvidiaProvider,
    OpenAIProvider,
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


def test_groq_provider_streaming_and_params() -> None:
    captured: dict[str, Any] = {}
    payload = _sample_action_json()
    chunks = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=payload[:20]))]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=payload[20:]))]),
    ]

    class _FakeCompletions:
        def create(self, **kwargs: Any):
            captured.update(kwargs)
            return iter(chunks)

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
    provider = GroqProvider(client=fake_client)
    action = provider.propose_action(
        instruction="Type Hello in Word",
        observation={"ui": {"window": {"title": "Word"}}},
        plan=["Type Hello"],
        trace_events=[],
        system_prompt="System",
    )

    assert captured["model"] == "qwen/qwen3.8-27b"
    assert captured["temperature"] == 0.6
    assert captured["max_completion_tokens"] == 2048
    assert captured["top_p"] == 0.95
    assert captured["reasoning_effort"] == "default"
    assert captured["stream"] is True
    assert captured["stop"] is None
    assert action.app == "word"
    assert action.operation == "type"
    assert action.parameters == {"value": "Hello"}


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


def test_router_registers_all_three_providers() -> None:
    router = LLMRouter.with_defaults(default_provider="groq")
    assert isinstance(router.get("groq"), GroqProvider)
    assert isinstance(router.get("openai"), OpenAIProvider)
    assert isinstance(router.get("gemini"), GeminiProvider)
    assert isinstance(router.get("nvidia"), NvidiaProvider)
    assert isinstance(router.get(), GroqProvider)


def test_nvidia_provider_streaming_and_params() -> None:
    captured: dict[str, Any] = {}
    payload = _sample_action_json()
    sse_lines = [
        f"data: {json.dumps({'choices': [{'delta': {'content': payload[:20]}}]})}".encode(),
        f"data: {json.dumps({'choices': [{'delta': {'content': payload[20:]}}]})}".encode(),
        b"data: [DONE]",
    ]

    class _FakeStreamResponse:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            return iter(sse_lines)

    class _FakeHttpClient:
        def stream(self, method: str, url: str, **kwargs: Any):
            captured["method"] = method
            captured["url"] = url
            captured.update(kwargs)
            return _FakeStreamResponse()

    provider = NvidiaProvider(api_key="nvapi-test", client=_FakeHttpClient())
    action = provider.propose_action(
        instruction="Type Hello in Word",
        observation={"ui": {"window": {"title": "Word"}}},
        plan=["Type Hello"],
        trace_events=[],
        system_prompt="System",
    )

    assert captured["method"] == "POST"
    assert captured["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer nvapi-test"
    assert captured["headers"]["Accept"] == "text/event-stream"
    assert captured["json"]["model"] == "minimaxai/minimax-m3.1-flash"
    assert captured["json"]["max_tokens"] == 16384
    assert captured["json"]["seed"] == 0
    assert captured["json"]["stream"] is True
    assert captured["json"]["temperature"] == 1.0
    assert captured["json"]["top_p"] == 0.95
    assert action.app == "word"
    assert action.operation == "type"
    assert action.parameters == {"value": "Hello"}


def test_nvidia_provider_non_streaming() -> None:
    captured: dict[str, Any] = {}

    class _FakeResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"choices": [{"message": {"content": _sample_action_json()}}]}

    class _FakeHttpClient:
        def post(self, url: str, **kwargs: Any):
            captured["url"] = url
            captured.update(kwargs)
            return _FakeResponse()

    provider = NvidiaProvider(api_key="nvapi-test", client=_FakeHttpClient(), stream=False)
    action = provider.propose_action(
        instruction="Type Hello",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert captured["headers"]["Accept"] == "application/json"
    assert captured["json"]["stream"] is False
    assert action.operation == "type"


def test_nvidia_provider_retries_read_timeout() -> None:
    import httpx

    calls = 0
    payload = _sample_action_json()
    sse_lines = [
        f"data: {json.dumps({'choices': [{'delta': {'content': payload}}]})}".encode(),
        b"data: [DONE]",
    ]

    class _FakeStreamResponse:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_lines(self):
            return iter(sse_lines)

    class _FakeHttpClient:
        def stream(self, method: str, url: str, **kwargs: Any):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise httpx.ReadTimeout("The read operation timed out")
            return _FakeStreamResponse()

    provider = NvidiaProvider(
        api_key="nvapi-test",
        client=_FakeHttpClient(),
        max_retries=2,
        retry_delay=0.0,
    )
    action = provider.propose_action(
        instruction="Type Hello in Word",
        observation={},
        plan=[],
        trace_events=[],
        system_prompt="System",
    )
    assert calls == 2
    assert action.app == "word"
    assert action.operation == "type"


def test_nvidia_provider_retry_exhaustion_raises_contextual_error() -> None:
    import httpx
    import pytest

    calls = 0

    class _AlwaysTimeoutClient:
        def stream(self, method: str, url: str, **kwargs: Any):
            nonlocal calls
            calls += 1
            raise httpx.ReadTimeout("The read operation timed out")

    provider = NvidiaProvider(
        api_key="nvapi-test",
        model="test/model",
        client=_AlwaysTimeoutClient(),
        timeout=12.0,
        max_retries=1,
        retry_delay=0.0,
    )
    with pytest.raises(RuntimeError, match="test/model.*2 attempt\\(s\\).*timeout=12.0s") as exc_info:
        provider.propose_action(
            instruction="Type Hello in Word",
            observation={},
            plan=[],
            trace_events=[],
            system_prompt="System",
        )
    assert calls == 2
    assert isinstance(exc_info.value.__cause__, httpx.ReadTimeout)


def test_nvidia_provider_clamps_negative_max_retries() -> None:
    import httpx
    import pytest

    calls = 0

    class _AlwaysTimeoutClient:
        def stream(self, method: str, url: str, **kwargs: Any):
            nonlocal calls
            calls += 1
            raise httpx.ReadTimeout("timed out")

    provider = NvidiaProvider(
        api_key="nvapi-test",
        client=_AlwaysTimeoutClient(),
        max_retries=-3,
        retry_delay=0.0,
    )
    assert provider.max_retries == 0
    with pytest.raises(RuntimeError, match="1 attempt\\(s\\)"):
        provider.propose_action(
            instruction="Type Hello",
            observation={},
            plan=[],
            trace_events=[],
            system_prompt="System",
        )
    assert calls == 1
