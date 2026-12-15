"""Anthropic Messages API language model provider for ArsiDesk."""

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
    """Calls Anthropic /v1/messages API and parses ProposedAction."""

    name = "anthropic"

    def __init__(
        self,
        *,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        client: Any | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: float | None = None,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        self._api_key = api_key
        self._base_url = (base_url or "https://api.anthropic.com").rstrip("/")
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

    def _messages_url(self) -> str:
        if self._base_url.endswith("/v1"):
            return f"{self._base_url}/messages"
        return f"{self._base_url}/v1/messages"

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
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": user_content}],
        }
        if system_prompt:
            payload["system"] = system_prompt

        url = self._messages_url()
        if self._client is not None:
            response = self._client.post(url, headers=headers, json=payload)
        else:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, headers=headers, json=payload)

        if getattr(response, "status_code", 200) >= 400:
            raise RuntimeError(
                f"Anthropic API {response.status_code}: {getattr(response, 'text', '')[:300]}"
            )
        response.raise_for_status()
        data = response.json()
        blocks = data.get("content") or []
        parts = [
            str(block.get("text", ""))
            for block in blocks
            if isinstance(block, dict) and block.get("type", "text") == "text"
        ]
        return parse_proposed_action("".join(parts))
