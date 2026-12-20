"""Task planner: loads system and app-skill prompts and asks the LLMProvider for the next action."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from arsidesk.agent.schemas import ProposedAction
from arsidesk.guardrail import mask_pii, sanitize_text_for_llm
from arsidesk.llm.router import LLMRouter

logger = logging.getLogger(__name__)

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_SKILLS_DIR = _PROMPTS_DIR / "skills"
_KNOWN_SKILLS = ("word", "excel", "powerpoint", "outlook")


def load_system_prompt() -> str:
    path = _PROMPTS_DIR / "system.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def load_skill_prompt(app_name: str | None = None, instruction: str = "") -> str:
    """Load the matching Office skill markdown prompt by app name or instruction keywords."""
    candidates: list[str] = []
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
        provider_name: str | None = None,
        fallback_providers: Sequence[str] | None = None,
    ) -> None:
        self.router = router
        self.provider_name = provider_name
        self.fallback_providers = list(fallback_providers or [])
        self.system_prompt = load_system_prompt()

    def propose_next_action(
        self,
        *,
        instruction: str,
        observation: dict[str, Any],
        plan: list[str],
        trace_events: list[dict[str, Any]],
        app_name: str | None = None,
        available_actions: list[dict[str, Any]] | None = None,
        short_term_memory: str = "",
    ) -> ProposedAction:
        skill_prompt = load_skill_prompt(app_name=app_name, instruction=instruction)
        sections = [self.system_prompt]
        if skill_prompt:
            sections.append(skill_prompt)
        if short_term_memory.strip():
            sections.append(
                "## Recent Session Memory\n" + sanitize_text_for_llm(short_term_memory.strip())
            )
        if available_actions:
            compact_actions = [
                f"{a['name']}({', '.join(a.get('required', []))})"
                for a in available_actions
                if a.get("name")
            ]
            sections.append(
                "## Available CUA Actions\n" + ", ".join(compact_actions)
            )
        combined_prompt = mask_pii("\n\n".join(s for s in sections if s).strip())
        primary = (self.provider_name or self.router.default_provider).casefold()
        candidates = [primary] + [
            name.casefold() for name in self.fallback_providers if name.casefold() != primary
        ]
        last_exc: Exception | None = None
        for idx, name in enumerate(candidates):
            provider = self.router.get(name)
            try:
                return provider.propose_action(
                    instruction=instruction,
                    observation=observation,
                    plan=plan,
                    trace_events=trace_events,
                    system_prompt=combined_prompt,
                )
            except Exception as exc:  # noqa: BLE001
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
