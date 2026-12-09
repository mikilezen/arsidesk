"""Task planner: loads system and app-skill prompts and asks the LLMProvider for the next action."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.router import LLMRouter

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_SKILLS_DIR = _PROMPTS_DIR / "skills"
_KNOWN_SKILLS = ("word", "excel", "powerpoint", "outlook")


def load_system_prompt() -> str:
    path = _PROMPTS_DIR / "system.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def load_skill_prompt(app_name: Optional[str] = None, instruction: str = "") -> str:
    """Load the matching Office skill markdown prompt by app name or instruction keywords."""
    candidates: List[str] = []
    if app_name:
        candidates.append(app_name.casefold())
    text = instruction.casefold()
    for skill in _KNOWN_SKILLS:
        if skill in text and skill not in candidates:
            candidates.append(skill)
    for name in candidates:
        path = _SKILLS_DIR / f"{name}.md"
        if path.exists():
            return path.read_text(encoding="utf-8")
    return ""


class TaskPlanner:
    """Uses the selected LLMProvider to propose the next structured desktop action."""

    def __init__(self, router: LLMRouter, provider_name: Optional[str] = None) -> None:
        self.router = router
        self.provider_name = provider_name
        self.system_prompt = load_system_prompt()

    def propose_next_action(
        self,
        *,
        instruction: str,
        observation: Dict[str, Any],
        plan: List[str],
        trace_events: List[Dict[str, Any]],
        app_name: Optional[str] = None,
    ) -> ProposedAction:
        provider = self.router.get(self.provider_name)
        skill_prompt = load_skill_prompt(app_name=app_name, instruction=instruction)
        combined_prompt = (
            f"{self.system_prompt}\n\n{skill_prompt}".strip()
            if skill_prompt
            else self.system_prompt
        )
        return provider.propose_action(
            instruction=instruction,
            observation=observation,
            plan=plan,
            trace_events=trace_events,
            system_prompt=combined_prompt,
        )
