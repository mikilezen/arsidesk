"""Groq language model provider for ArsiDesk."""

from __future__ import annotations

import os
from typing import Any

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class GroqProvider(LLMProvider):
    """Calls Groq chat completions with streaming enabled and parses ProposedAction."""

    name = "groq"

    def __init__(
        self,
        *,
        model: str | None = None,
        api_key: str | None = None,
        client: Any | None = None,
        temperature: float = 0.6,
        max_completion_tokens: int | None = None,
        top_p: float = 0.95,
        reasoning_effort: str = "default",
        timeout: float | None = None,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_GROQ_MODEL", "qwen/qwen3.8-27b")
        self._api_key = api_key
        self._client = client
        self.temperature = temperature
        self.max_completion_tokens = (
            max_completion_tokens
            if max_completion_tokens is not None
            else int(os.getenv("ARSIDESK_GROQ_MAX_TOKENS", "512"))
        )
        self.top_p = top_p
        self.reasoning_effort = reasoning_effort
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "30"))

    @property
    def client(self) -> Any:
        if self._client is None:
            from groq import Groq

            kwargs: dict[str, Any] = {"timeout": self.timeout}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = Groq(**kwargs)
        return self._client

    def propose_action(
        self,
        *,
        instruction: str,
        observation: dict[str, Any],
        plan: list[str],
        trace_events: list[dict[str, Any]],
        system_prompt: str = "",
    ) -> ProposedAction:
        user_content = build_planner_user_message(
            instruction=instruction,
            observation=observation,
            plan=plan,
            trace_events=trace_events,
        )
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_content})

        completion = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_completion_tokens=self.max_completion_tokens,
            top_p=self.top_p,
            reasoning_effort=self.reasoning_effort,
            stream=True,
            stop=None,
        )
        parts: list[str] = []
        for chunk in completion:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                parts.append(delta)
        return parse_proposed_action("".join(parts))
