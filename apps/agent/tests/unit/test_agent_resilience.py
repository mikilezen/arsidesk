"""Unit tests for agent timeouts, fallbacks, and UI-change verification."""

from __future__ import annotations

import time
from typing import Any, Dict, List

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.base import LLMProvider, parse_proposed_action
from arsidesk.llm.cloudflare import CloudflareProvider
from arsidesk.llm.openrouter import OpenRouterProvider
from arsidesk.llm.router import LLMRouter
from arsidesk.verify.checker import verify_execution


class _FailLLM(LLMProvider):
    name = "fail"

    def propose_action(self, **kwargs: Any) -> ProposedAction:
        raise TimeoutError("simulated timeout")


class _OkLLM(LLMProvider):
    name = "ok"

    def __init__(self) -> None:
        self.calls = 0

    def propose_action(self, **kwargs: Any) -> ProposedAction:
        self.calls += 1
        if self.calls == 1:
            return ProposedAction(app="word", operation="type", parameters={"value": "Hi"})
        return ProposedAction(app="word", operation="checkpoint", done=True)


class _SlowObserveBridge:
    def __init__(self) -> None:
        self.observe_lights: List[bool] = []

    def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
        args = dict(arguments or {})
        if name == "computer.observe":
            light = bool(args.get("light"))
            self.observe_lights.append(light)
            if not light:
                time.sleep(0.25)
            return {
                "isError": False,
                "structuredContent": {"observation_id": "obs_1", "current_state": {"ui": {}}},
            }
        return {
            "isError": False,
            "structuredContent": {"observation_id": "obs_2", "stage": {"status": "completed"}},
        }


def test_observe_timeout_falls_back_to_light_and_llm_falls_back() -> None:
    router = LLMRouter({"fail": _FailLLM(), "ok": _OkLLM()}, default_provider="fail")
    planner = TaskPlanner(router, fallback_providers=["ok"])
    bridge = _SlowObserveBridge()
    graph = ArsiDeskGraph(
        planner=planner,
        executor=ActionExecutor(ToolRouter(bridge=bridge)),
        observe_timeout=0.05,
    )

    result = graph.invoke({"task_id": "t-resilience", "instruction": "Type Hi in Word"})
    assert result["status"] == "completed"
    assert False in bridge.observe_lights and True in bridge.observe_lights


def test_verify_execution_detects_unchanged_and_changed_ui() -> None:
    action = ProposedAction(app="word", operation="double_click")
    same = verify_execution(
        action,
        {"isError": False, "structuredContent": {"observation_id": "obs_1", "stage": {"status": "completed"}}},
        pre_observation_id="obs_1",
    )
    assert same.verified is False
    assert same.needs_replan is True

    changed = verify_execution(
        action,
        {
            "isError": False,
            "structuredContent": {
                "observation_id": "obs_2",
                "current_state": {"ui": {"window": {"name": "Document1 - Word"}}},
                "stage": {"status": "completed"},
            },
        },
        pre_observation_id="obs_1",
        pre_observation={"ui": {"window": {"name": "Word"}}},
    )
    assert changed.verified is True
    assert "Document1 - Word" in changed.details


def test_parse_proposed_action_ignores_think_tags() -> None:
    raw = '<think>Maybe {invalid json} here</think>\n{"app":"word","operation":"click","reason":"focus","done":false}'
    parsed = parse_proposed_action(raw)
    assert parsed.app == "word"
    assert parsed.operation == "click"


def test_observe_falls_back_to_desktop_on_app_window_not_found() -> None:
    class _AppMissingBridge:
        def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
            args = dict(arguments or {})
            if name == "computer.observe" and args.get("app") == "word":
                return {"isError": True, "structuredContent": {"error": "app_window_not_found"}}
            return {
                "isError": False,
                "structuredContent": {
                    "observation_id": "desk_1",
                    "current_state": {"ui": {"open_windows": [{"title": "Desktop"}]}},
                },
            }

    router = LLMRouter({"ok": _OkLLM()}, default_provider="ok")
    graph = ArsiDeskGraph(planner=TaskPlanner(router), executor=ActionExecutor(ToolRouter(bridge=_AppMissingBridge())))
    obs = graph.observe_node({"proposed_action": {"app": "word"}, "iteration": 0})
    assert obs["observation"]["ui"]["open_windows"] == [{"title": "Desktop"}]
    assert obs["observation_id"] == "desk_1"


def test_vision_fallback_and_tool_discovery() -> None:
    class _VisionBridge:
        def __init__(self) -> None:
            self.screenshots: List[bool] = []

        def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
            args = dict(arguments or {})
            if name == "computer.describe":
                return {"isError": False, "structuredContent": {"actions": [{"name": "type", "required": ["value"]}]}}
            if name == "computer.observe":
                self.screenshots.append(bool(args.get("include_screenshot")))
                return {
                    "isError": False,
                    "structuredContent": {
                        "observation_id": "obs_v",
                        "current_state": {"ui": {"elements": [], "truncated": True}},
                    },
                }
            return {"isError": False, "structuredContent": {"observation_id": "obs_after", "stage": {"status": "completed"}}}

    class _PromptCaptureLLM(LLMProvider):
        name = "test"

        def __init__(self) -> None:
            self.last_prompt = ""

        def propose_action(self, **kwargs: Any) -> ProposedAction:
            self.last_prompt = kwargs.get("system_prompt", "")
            return ProposedAction(app="word", operation="checkpoint", done=True)

    llm = _PromptCaptureLLM()
    planner = TaskPlanner(LLMRouter({"test": llm}, default_provider="test"))
    bridge = _VisionBridge()
    graph = ArsiDeskGraph(
        planner=planner,
        executor=ActionExecutor(ToolRouter(bridge=bridge)),
        enable_vision_fallback=True,
        enable_tool_discovery=True,
    )
    res = graph.invoke({"task_id": "t-vis", "instruction": "Check Word"})
    assert res["status"] == "completed"
    assert bridge.screenshots == [False, True]
    assert "Available CUA Actions" in llm.last_prompt


def test_done_true_on_action_still_executes_before_completing() -> None:
    class _DoneOnTypeLLM(LLMProvider):
        name = "done_type"

        def propose_action(self, **kwargs: Any) -> ProposedAction:
            return ProposedAction(
                app="word",
                operation="type",
                parameters={"value": "Hello ArsiDesk"},
                done=True,
            )

    class _ExecBridge:
        def __init__(self) -> None:
            self.performed = False

        def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
            if name == "computer.observe":
                return {"isError": False, "structuredContent": {"observation_id": "o1", "current_state": {"ui": {}}}}
            self.performed = True
            return {"isError": False, "structuredContent": {"observation_id": "o2", "stage": {"status": "completed"}}}

    bridge = _ExecBridge()
    graph = ArsiDeskGraph(
        planner=TaskPlanner(LLMRouter({"done_type": _DoneOnTypeLLM()}, default_provider="done_type")),
        executor=ActionExecutor(ToolRouter(bridge=bridge)),
    )
    res = graph.invoke({"task_id": "t-done-exec", "instruction": "Type Hello ArsiDesk"})
    assert bridge.performed is True
    assert res["status"] == "completed"


def test_cloudflare_provider_and_router() -> None:
    class _FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> Dict[str, Any]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"app":"word","operation":"type","parameters":{"value":"Hi"},"reason":"test","done":false}'
                        }
                    }
                ]
            }

    class _FakeHTTPClient:
        def __init__(self) -> None:
            self.last_url = ""
            self.last_json: Dict[str, Any] = {}

        def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]) -> _FakeResponse:
            self.last_url = url
            self.last_json = json
            return _FakeResponse()

    http_client = _FakeHTTPClient()
    cf = CloudflareProvider(account_id="acc123", api_token="tok456", client=http_client)
    action = cf.propose_action(instruction="Type Hi", observation={}, plan=[], trace_events=[])
    assert action.app == "word" and action.parameters["value"] == "Hi"
    assert "acc123" in http_client.last_url
    assert LLMRouter.with_defaults().get("cloudflare").name == "cloudflare"


def test_openrouter_provider_and_router() -> None:
    class _FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> Dict[str, Any]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"app":"word","operation":"type","parameters":{"value":"Hi"},"reason":"test","done":false}'
                        }
                    }
                ]
            }

    class _FakeHTTPClient:
        def __init__(self) -> None:
            self.last_url = ""
            self.last_json: Dict[str, Any] = {}

        def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]) -> _FakeResponse:
            self.last_url = url
            self.last_json = json
            return _FakeResponse()

    http_client = _FakeHTTPClient()
    or_provider = OpenRouterProvider(api_key="or-key", client=http_client)
    action = or_provider.propose_action(instruction="Type Hi", observation={}, plan=[], trace_events=[])
    assert action.app == "word" and action.parameters["value"] == "Hi"
    assert http_client.last_url == "https://openrouter.ai/api/v1/chat/completions"
    assert http_client.last_json["model"] == "meta/muse-ember-1.1:free"
    assert LLMRouter.with_defaults().get("openrouter").name == "openrouter"




