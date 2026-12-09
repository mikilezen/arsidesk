"""End-to-end unit test for the ArsiDesk LangGraph agent loop with Office skill prompts."""

from __future__ import annotations

from typing import Any, Dict, List

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner, load_skill_prompt
from arsidesk.agent.schemas import ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.base import LLMProvider
from arsidesk.llm.router import LLMRouter


class _FakeLLM(LLMProvider):
    name = "fake"

    def __init__(self) -> None:
        self.calls = 0
        self.last_system_prompt = ""

    def propose_action(
        self,
        *,
        instruction: str,
        observation: Dict[str, Any],
        plan: List[str],
        trace_events: List[Dict[str, Any]],
        system_prompt: str = "",
    ) -> ProposedAction:
        self.calls += 1
        self.last_system_prompt = system_prompt
        if self.calls == 1:
            return ProposedAction(
                app="word",
                operation="type",
                parameters={"value": "Hello ArsiDesk"},
                reason="Write greeting into Word",
                expected_outcome="Text appears in Word",
            )
        return ProposedAction(app="word", operation="checkpoint", done=True)


class _FakeBridge:
    def __init__(self) -> None:
        self.calls: List[tuple[str, Dict[str, Any]]] = []

    def call(self, name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
        args = dict(arguments or {})
        self.calls.append((name, args))
        if name == "computer.observe":
            assert args.get("include_screenshot") is False
            return {
                "isError": False,
                "structuredContent": {
                    "observation_id": "obs_123",
                    "current_state": {"ui": {"window": {"title": "Document1 - Word"}}},
                },
            }
        return {
            "isError": False,
            "structuredContent": {"stage": {"status": "completed"}},
        }


def test_agent_loop_scrapes_without_screenshots_and_loads_skill() -> None:
    fake_llm = _FakeLLM()
    llm_router = LLMRouter({"fake": fake_llm}, default_provider="fake")
    planner = TaskPlanner(llm_router)
    bridge = _FakeBridge()
    executor = ActionExecutor(ToolRouter(bridge=bridge))
    graph = ArsiDeskGraph(planner=planner, executor=executor)

    result = graph.invoke({
        "task_id": "t1",
        "instruction": "Type Hello ArsiDesk in Word",
        "plan": ["Open Word and insert text"],
    })

    assert result["status"] == "completed"
    assert "Microsoft Word Automation Skill" in fake_llm.last_system_prompt
    assert len(result["trace_events"]) == 1
    assert result["trace_events"][0]["verification"]["verified"] is True
    assert bridge.calls[0][0] == "computer.observe"
    assert bridge.calls[1][0] == "computer.perform"
    assert bridge.calls[1][1]["include_screenshot"] is False
    assert bridge.calls[1][1]["expected_observation_id"] == "obs_123"


def test_all_office_skill_prompts_exist() -> None:
    for skill in ("word", "excel", "powerpoint", "outlook"):
        content = load_skill_prompt(app_name=skill)
        assert content.strip(), f"Missing skill prompt for {skill}"
