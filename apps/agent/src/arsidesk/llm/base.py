"""Shared language model interface and structured I/O helpers for ArsiDesk."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from arsidesk.agent.schemas import ProposedAction

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

PROPOSED_ACTION_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "app": {"type": "string"},
        "operation": {"type": "string"},
        "target": {
            "anyOf": [
                {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "automation_id": {"type": "string"},
                        "control_type": {"type": "string"},
                        "role": {"type": "string"},
                    },
                    "additionalProperties": True,
                },
                {"type": "string"},
                {"type": "null"},
            ]
        },
        "parameters": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "key": {"type": "string"},
                "state": {"type": "string"},
                "amount": {"type": "integer"},
                "seconds": {"type": "number"},
                "option": {"type": "string"},
                "app": {"type": "string"},
                "replace_existing": {"type": "boolean"},
                "is_editable": {"type": "boolean"},
            },
            "additionalProperties": True,
        },
        "thought": {"type": "string"},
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


def _compact_observation(observation: Dict[str, Any]) -> Dict[str, Any]:
    """Keep essential desktop/UI context while bounding element counts for LLM TPM limits."""
    if not isinstance(observation, dict):
        return {}
    obs = dict(observation)
    ui = obs.get("ui")
    if isinstance(ui, dict):
        ui_copy = dict(ui)
        if isinstance(ui_copy.get("elements"), list) and len(ui_copy["elements"]) > 80:
            ui_copy["elements"] = ui_copy["elements"][:80]
            ui_copy["truncated"] = True
        if isinstance(ui_copy.get("open_windows"), list) and len(ui_copy["open_windows"]) > 12:
            ui_copy["open_windows"] = ui_copy["open_windows"][:12]
        obs["ui"] = ui_copy
    return obs


def _compact_trace(trace_events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Summarize the last 3 trace events to avoid sending redundant payload tokens."""
    out: List[Dict[str, Any]] = []
    for ev in trace_events[-3:]:
        act = ev.get("action") or {}
        ver = ev.get("verification") or {}
        pol = ev.get("policy_decision") or {}
        out.append({
            "step": ev.get("step"),
            "app": act.get("app"),
            "operation": act.get("operation"),
            "reason": act.get("reason"),
            "policy": pol.get("decision"),
            "verified": ver.get("verified"),
            "details": ver.get("details"),
        })
    return out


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
        "observation": _compact_observation(observation),
        "recent_trace": _compact_trace(trace_events),
    }
    return json.dumps(payload, ensure_ascii=True, default=str)


def parse_proposed_action(raw_text: str) -> ProposedAction:
    """Parse JSON (or fenced JSON) from a model response into ProposedAction."""
    text = _THINK_RE.sub("", raw_text or "").strip()
    match = _FENCE_RE.search(text)
    if match:
        return ProposedAction.model_validate(json.loads(match.group(1).strip()))
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch == "{":
            try:
                data, _ = decoder.raw_decode(text[idx:])
                if isinstance(data, dict):
                    return ProposedAction.model_validate(data)
            except json.JSONDecodeError:
                continue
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
