"""Shared language model interface and structured I/O helpers for ArsiDesk."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from arsidesk.agent.schemas import ProposedAction

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)

PROPOSED_ACTION_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "app": {"type": "string"},
        "operation": {"type": "string"},
        "target": {},
        "parameters": {"type": "object"},
        "reason": {"type": "string"},
        "expected_outcome": {"type": "string"},
        "source_path": {"type": ["string", "null"]},
        "destination_path": {"type": ["string", "null"]},
        "recipient": {"type": ["string", "null"]},
        "file_path": {"type": ["string", "null"]},
        "done": {"type": "boolean"},
    },
    "required": ["app", "operation", "reason", "done"],
}


def build_planner_user_message(
    *,
    instruction: str,
    observation: Dict[str, Any],
    plan: List[str],
    trace_events: List[Dict[str, Any]],
) -> str:
    """Build a deterministic, screenshot-free structured input message for the LLM."""
    payload = {
        "instruction": instruction,
        "plan": plan,
        "observation": observation,
        "recent_trace": trace_events[-5:],
    }
    return json.dumps(payload, ensure_ascii=True, default=str)


def parse_proposed_action(raw_text: str) -> ProposedAction:
    """Parse JSON (or fenced JSON) from a model response into ProposedAction."""
    text = (raw_text or "").strip()
    match = _FENCE_RE.search(text)
    if match:
        text = match.group(1).strip()
    elif not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    data = json.loads(text)
    return ProposedAction.model_validate(data)


class LLMProvider(ABC):
    """Abstract base class for OpenAI, Gemini, and Groq model providers."""

    name: str = "base"

    @abstractmethod
    def propose_action(
        self,
        *,
        instruction: str,
        observation: Dict[str, Any],
        plan: List[str],
        trace_events: List[Dict[str, Any]],
        system_prompt: str = "",
    ) -> ProposedAction:
        """Return a structured ProposedAction for the current desktop state."""
