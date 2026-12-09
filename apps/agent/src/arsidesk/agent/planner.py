"""Task planner: loads system and app-skill prompts and asks the LLMProvider for the next action."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.router import LLMRouter
from arsidesk.llm.usage import UsageTracker

logger = logging.getLogger(__name__)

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

    def __init__(
        self,
        router: LLMRouter,
        provider_name: Optional[str] = None,
        fallback_providers: Optional[Sequence[str]] = None,
        usage_tracker: Optional[UsageTracker] = None,
    ) -> None:
        self.router = router
        self.provider_name = provider_name
        self.fallback_providers = list(fallback_providers or [])
        self.usage_tracker = usage_tracker or UsageTracker()
        self.system_prompt = load_system_prompt()

    def propose_next_action(
        self,
        *,
        instruction: str,
        observation: Dict[str, Any],
        plan: List[str],
        trace_events: List[Dict[str, Any]],
        app_name: Optional[str] = None,
        available_actions: Optional[List[Dict[str, Any]]] = None,
        memory: Optional[Dict[str, Any]] = None,
    ) -> ProposedAction:
        skill_prompt = load_skill_prompt(app_name=app_name, instruction=instruction)
        sections = [self.system_prompt]
        if skill_prompt:
            sections.append(skill_prompt)
        if available_actions:
            sections.append(
                "## Available CUA Actions (from computer.describe)\n"
                + json.dumps(available_actions, ensure_ascii=True)
            )
        if memory:
            sections.append(
                "## Personal Memory\n"
                + json.dumps(memory, ensure_ascii=True, default=str)
            )
        combined_prompt = "\n\n".join(s for s in sections if s).strip()
        primary = (self.provider_name or self.router.default_provider).casefold()
        candidates = [primary] + [
            name.casefold() for name in self.fallback_providers if name.casefold() != primary
        ]
        last_exc: Optional[Exception] = None
        for idx, name in enumerate(candidates):
            provider = self.router.get(name)
            try:
                action = provider.propose_action(
                    instruction=instruction,
                    observation=observation,
                    plan=plan,
                    trace_events=trace_events,
                    system_prompt=combined_prompt,
                )
                self.usage_tracker.record_success(name)
                return action
            except Exception as exc:
                self.usage_tracker.record_failure(name)
                last_exc = exc
                if idx + 1 < len(candidates):
                    logger.warning(
                        "LLM provider %r failed (%s); falling back to %r.",
                        name,
                        exc,
                        candidates[idx + 1],
                    )
        assert last_exc is not None
        raise last_exc
