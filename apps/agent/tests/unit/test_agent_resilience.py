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

