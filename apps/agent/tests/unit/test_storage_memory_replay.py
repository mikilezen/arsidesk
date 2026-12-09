"""Unit tests for LocalStore, PersonalMemory, policy-checked replay, and UsageTracker."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict, List

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.base import LLMProvider
from arsidesk.llm.router import LLMRouter
from arsidesk.llm.usage import UsageTracker
from arsidesk.memory.personal import PersonalMemory
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.storage.db import LocalStore
from arsidesk.trace.replay import is_replayable_trace, replay_trace


def test_local_store_and_personal_memory() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = LocalStore(Path(tmp) / "test.db")
        mem = PersonalMemory(store)
        mem.set("default_folder", "C:/Users/Test/Documents")
        mem.set("language", "en")
        assert mem.get("default_folder") == "C:/Users/Test/Documents"
        assert mem.as_dict() == {"default_folder": "C:/Users/Test/Documents", "language": "en"}
        assert mem.delete("language") is True
        assert mem.get("language") is None

        store.save_trace(
            task_id="t1",
            instruction="Test",
            status="completed",
            events=[{"step": 1, "verification": {"verified": True}}],
        )
        loaded = store.get_trace("t1")
        assert loaded is not None and loaded["status"] == "completed"
        assert len(store.list_traces()) == 1


def test_replay_requires_verified_completed_trace_and_rechecks_policy() -> None:
    class _Bridge:
        def __init__(self) -> None:
            self.calls: List[str] = []

        def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
            self.calls.append(name)
            return {"isError": False, "structuredContent": {"stage": {"status": "completed"}}}

    unverified = {"task_id": "t0", "status": "completed", "events": [{"verification": {"verified": False}}]}
    assert is_replayable_trace(unverified) is False
    try:
        replay_trace(unverified, executor=ActionExecutor(ToolRouter(bridge=_Bridge())))
        raise AssertionError("Expected ValueError for unverified trace")
    except ValueError:
        pass

    verified_replace = {
        "task_id": "t1",
        "status": "completed",
        "events": [
            {
                "action": {
                    "app": "word",
                    "operation": "type",
                    "parameters": {"value": "x", "replace_existing": True},
                },
                "verification": {"verified": True},
            }
        ],
    }
    bridge = _Bridge()
    blocked = replay_trace(
        verified_replace,
        executor=ActionExecutor(ToolRouter(bridge=bridge)),
        policy_engine=PolicyEngine(PolicyConfig(allow_replace_delete=False)),
    )
    assert blocked["status"] == "stopped"
    assert bridge.calls == []

    verified_ok = {
        "task_id": "t2",
        "status": "completed",
        "events": [
            {
                "action": {"app": "word", "operation": "type", "parameters": {"value": "Hi"}},
                "verification": {"verified": True},
            }
        ],
    }
    ok_res = replay_trace(verified_ok, executor=ActionExecutor(ToolRouter(bridge=bridge)))
    assert ok_res["status"] == "completed"
    assert bridge.calls == ["computer.perform"]


def test_usage_tracker_and_vision_fallback_plus_describe() -> None:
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

    class _LLM(LLMProvider):
        name = "test"

        def __init__(self) -> None:
            self.last_prompt = ""

        def propose_action(self, **kwargs: Any) -> ProposedAction:
            self.last_prompt = kwargs.get("system_prompt", "")
            return ProposedAction(app="word", operation="checkpoint", done=True)

    tracker = UsageTracker()
    llm = _LLM()
    planner = TaskPlanner(LLMRouter({"test": llm}, default_provider="test"), usage_tracker=tracker)
    bridge = _VisionBridge()
    graph = ArsiDeskGraph(
        planner=planner,
        executor=ActionExecutor(ToolRouter(bridge=bridge)),
        enable_vision_fallback=True,
        enable_tool_discovery=True,
    )
    res = graph.invoke({"task_id": "t-vis", "instruction": "Check Word", "memory": {"pref": "a4"}})
    assert res["status"] == "completed"
    assert bridge.screenshots == [False, True]
    assert "Available CUA Actions" in llm.last_prompt
    assert "Personal Memory" in llm.last_prompt
    assert tracker.summary()["test"]["calls"] == 1
