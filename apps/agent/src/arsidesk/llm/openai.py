"""OpenAI language model provider for ArsiDesk."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class OpenAIProvider(LLMProvider):
    """Calls OpenAI chat completions with JSON object output and parses ProposedAction."""

    name = "openai"

    def __init__(
        self,
        *,
        model: Optional[str] = None,
        client: Optional[Any] = None,
        temperature: float = 0.2,
        timeout: Optional[float] = None,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_OPENAI_MODEL", "gpt-4.1-mini")
        self._client = client
        self.temperature = temperature
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "30"))

    @property
    def client(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(timeout=self.timeout)
        return self._client

    def propose_action(
        self,
        *,
        instruction: str,
        observation: Dict[str, Any],
        plan: List[str],
        trace_events: List[Dict[str, Any]],
        system_prompt: str = "",
    ) -> ProposedAction:
        user_content = build_planner_user_message(
            instruction=instruction,
            observation=observation,
            plan=plan,
            trace_events=trace_events,
        )
        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_content})

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            response_format={"type": "json_object"},
        )
        raw_text = response.choices[0].message.content or ""
        return parse_proposed_action(raw_text)
