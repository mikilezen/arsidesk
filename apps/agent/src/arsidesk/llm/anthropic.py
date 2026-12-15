"""Anthropic language model provider for ArsiDesk."""

from __future__ import annotations

import os
from typing import Any

import httpx

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class AnthropicProvider(LLMProvider):
    """Calls Anthropic Messages API and parses ProposedAction."""

    name = "anthropic"

    def __init__(
        self,
        *,
        model: str | None = None,
        api_key: str | None = None,
        client: Any | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: float | None = None,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_ANTHROPIC_MODEL", "claude-sonnet-4-5")
        self._api_key = api_key
        self._client = client
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "30"))

    @property
    def api_key(self) -> str:
        value = self._api_key or os.getenv("ANTHROPIC_API_KEY", "")
        if not value:
            raise ValueError("ANTHROPIC_API_KEY is not set.")
        return value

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

        if self._client is not None:
            kwargs: dict[str, Any] = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": user_content}],
            }
            if system_prompt:
                kwargs["system"] = system_prompt
            msg = self._client.messages.create(**kwargs)
            raw_text = "".join(
                getattr(block, "text", "") for block in getattr(msg, "content", [])
            )
            return parse_proposed_action(raw_text)

        try:
            from anthropic import Anthropic

            client = Anthropic(api_key=self.api_key, timeout=self.timeout)
            kwargs = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": user_content}],
            }
            if system_prompt:
                kwargs["system"] = system_prompt
            msg = client.messages.create(**kwargs)
            raw_text = "".join(
                getattr(block, "text", "") for block in getattr(msg, "content", [])
            )
            return parse_proposed_action(raw_text)
        except ImportError:
            payload: dict[str, Any] = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "messages": [{"role": "user", "content": user_content}],
            }
            if system_prompt:
                payload["system"] = system_prompt
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            raw_text = "".join(
                block.get("text", "")
                for block in data.get("content", [])
                if isinstance(block, dict)
            )
            return parse_proposed_action(raw_text)
