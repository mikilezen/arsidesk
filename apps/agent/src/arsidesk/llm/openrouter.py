"""OpenRouter language model provider for ArsiDesk."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class OpenRouterProvider(LLMProvider):
    """Calls OpenRouter chat completions API and parses ProposedAction."""

    name = "openrouter"

    def __init__(
        self,
        *,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        client: Optional[Any] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: Optional[float] = None,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_OPENROUTER_MODEL", "meta/muse-ember-1.1:free")
        self._api_key = api_key
        self._client = client
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "30"))

    @property
    def api_key(self) -> str:
        value = self._api_key or os.getenv("OPENROUTER_API_KEY", "")
        if not value:
            raise ValueError("OPENROUTER_API_KEY is not set.")
        return value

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

        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/mikilezen/arsidesk",
            "X-Title": "ArsiDesk",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        if self._client is not None:
            response = self._client.post(url, headers=headers, json=payload)
        else:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, headers=headers, json=payload)
        if getattr(response, "status_code", 200) >= 400:
            raise RuntimeError(f"OpenRouter API {response.status_code}: {getattr(response, 'text', '')[:300]}")
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return parse_proposed_action(content or "")
