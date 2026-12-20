"""Unit tests for the experimental Gemini Live API video-stream loop."""

from __future__ import annotations

import asyncio
import sys
import types as pytypes
from typing import Any

from arsidesk.agent.live_loop import LiveVideoAgentLoop
from arsidesk.policy.engine import PolicyConfig, PolicyEngine


class _FakeBlob:
    def __init__(self, data: bytes, mime_type: str) -> None:
        self.data = data
        self.mime_type = mime_type


class _FakeFunctionResponse:
    def __init__(self, id: str | None, name: str, response: dict[str, Any]) -> None:
        self.id = id
        self.name = name
        self.response = response


class _FakeLiveConnectConfig:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


class _FakeContent:
    def __init__(self, parts: list[Any]) -> None:
        self.parts = parts


class _FakePart:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeAudioTranscriptionConfig:
    pass


class _FakeModality:
    AUDIO = "AUDIO"
    TEXT = "TEXT"


class _FakeFunctionCall:
    def __init__(self, call_id: str, name: str, args: dict[str, Any]) -> None:
        self.id = call_id
        self.name = name
        self.args = args


class _FakeToolCall:
    def __init__(self, function_calls: list[_FakeFunctionCall]) -> None:
        self.function_calls = function_calls


class _FakeServerMessage:
    def __init__(
        self,
        *,
        tool_call: _FakeToolCall | None = None,
        go_away: Any = None,
        server_content: Any = None,
    ) -> None:
        self.tool_call = tool_call
        self.go_away = go_away
        self.server_content = server_content


class _FakeSession:
    def __init__(self, messages: list[_FakeServerMessage]) -> None:
        self._messages = list(messages)
        self.realtime_inputs: list[dict[str, Any]] = []
        self.tool_responses: list[list[Any]] = []
        self.closed = False

    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *_args: Any) -> None:
        self.closed = True

    async def send_realtime_input(self, **kwargs: Any) -> None:
        self.realtime_inputs.append(kwargs)

    async def send_tool_response(self, *, function_responses: list[Any]) -> None:
        self.tool_responses.append(function_responses)

    async def receive(self):
        while self._messages:
            yield self._messages.pop(0)
        await asyncio.sleep(0.05)


class _FakeLiveNamespace:
    def __init__(self, session: _FakeSession) -> None:
        self._session = session
        self.model: str | None = None
        self.config: Any = None

    def connect(self, *, model: str, config: Any) -> _FakeSession:
        self.model = model
        self.config = config
        return self._session


class _FakeClient:
    def __init__(self, session: _FakeSession) -> None:
        self.live = _FakeLiveNamespace(session)
        self.aio = pytypes.SimpleNamespace(live=self.live)


class _FakeExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, Any]] = []

    def execute(self, action: Any, decision: Any) -> dict[str, Any]:
        self.calls.append((action, decision))
        return {"isError": False, "structuredContent": {"ok": True, "verified": True}}


def _install_fake_genai(monkeypatch: Any) -> None:
    fake_types = pytypes.SimpleNamespace(
        Blob=_FakeBlob,
        FunctionResponse=_FakeFunctionResponse,
        LiveConnectConfig=_FakeLiveConnectConfig,
        Content=_FakeContent,
        Part=_FakePart,
        AudioTranscriptionConfig=_FakeAudioTranscriptionConfig,
        Modality=_FakeModality,
    )
    fake_genai = pytypes.SimpleNamespace(types=fake_types)
    fake_google = pytypes.SimpleNamespace(genai=fake_genai)
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)


def test_live_loop_streams_video_and_gates_allowed_action(monkeypatch: Any) -> None:
    _install_fake_genai(monkeypatch)
    session = _FakeSession([
        _FakeServerMessage(
            tool_call=_FakeToolCall([
                _FakeFunctionCall(
                    "call-1",
                    "propose_action",
                    {
                        "app": "generic",
                        "operation": "open_app",
                        "parameters": {"app": "notepad"},
                        "reason": "Open Notepad for the user",
                        "done": True,
                    },
                )
            ])
        )
    ])
    client = _FakeClient(session)
    executor = _FakeExecutor()

    loop = LiveVideoAgentLoop(
        executor=executor,  # type: ignore[arg-type]
        policy_engine=PolicyEngine(PolicyConfig()),
        frame_capture=lambda: b"\xff\xd8fake-jpeg\xff\xd9",
        frame_interval_s=0.1,
        client=client,
    )

    result = asyncio.run(loop.run(task_id="t-1", instruction="Open Notepad"))

    assert session.closed is True
    assert client.live.model == "gemini-4-live"
    assert any("video" in item and item["video"].mime_type == "image/jpeg" for item in session.realtime_inputs)
    assert any(item.get("text") == "Open Notepad" for item in session.realtime_inputs)
    assert len(executor.calls) == 1
    assert len(session.tool_responses) == 1
    assert session.tool_responses[0][0].name == "propose_action"
    assert len(result["trace_events"]) == 1
    assert result["status"] == "completed"


def test_live_loop_blocks_rejected_action_without_executing(monkeypatch: Any) -> None:
    _install_fake_genai(monkeypatch)
    session = _FakeSession([
        _FakeServerMessage(
            tool_call=_FakeToolCall([
                _FakeFunctionCall(
                    "call-2",
                    "propose_action",
                    {
                        "app": "explorer",
                        "operation": "delete_file",
                        "target": "C:/Users/demo/report.docx",
                        "source_path": "C:/Users/demo/report.docx",
                        "reason": "Delete report",
                        "done": False,
                    },
                )
            ])
        )
    ])
    client = _FakeClient(session)
    executor = _FakeExecutor()

    loop = LiveVideoAgentLoop(
        executor=executor,  # type: ignore[arg-type]
        policy_engine=PolicyEngine(PolicyConfig(allow_replace_delete=True)),
        approval_callback=lambda _action, _decision: False,
        frame_capture=lambda: b"\xff\xd8jpeg\xff\xd9",
        frame_interval_s=0.1,
        client=client,
    )

    result = asyncio.run(loop.run(task_id="t-2", instruction="Delete report"))

    assert session.closed is True
    assert len(executor.calls) == 0
    assert result["status"] == "rejected"
    assert len(result["trace_events"]) == 1
    assert result["trace_events"][0]["policy_decision"]["decision"] == "deny"
    assert session.tool_responses[0][0].response["blocked"] is True
