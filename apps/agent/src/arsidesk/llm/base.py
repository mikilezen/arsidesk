"""Shared language model interface for ArsiDesk task planning."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List

from arsidesk.agent.schemas import ProposedAction


class LLMProvider(ABC):
    """Abstract base class for OpenAI and Gemini model providers."""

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
