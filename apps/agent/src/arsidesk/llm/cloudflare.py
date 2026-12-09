"""Cloudflare Workers AI language model provider for ArsiDesk."""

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


class CloudflareProvider(LLMProvider):
    """Calls Cloudflare Workers AI OpenAI-compatible chat completions endpoint."""

    name = "cloudflare"

    def __init__(
        self,
        *,
        model: Optional[str] = None,
        account_id: Optional[str] = None,
        api_token: Optional[str] = None,
        client: Optional[Any] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout: Optional[float] = None,
    ) -> None:
        self.model = model or os.getenv(
            "ARSIDESK_CLOUDFLARE_MODEL",
            "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        )
        self._account_id = account_id
        self._api_token = api_token
        self._client = client
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "30"))

    @property
    def account_id(self) -> str:
        value = self._account_id or os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        if not value:
            raise ValueError("CLOUDFLARE_ACCOUNT_ID is not set.")
        return value

    @property
    def api_token(self) -> str:
        value = self._api_token or os.getenv("CLOUDFLARE_API_TOKEN", "")
        if not value:
            raise ValueError("CLOUDFLARE_API_TOKEN is not set.")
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

        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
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
            raise RuntimeError(f"Cloudflare API {response.status_code}: {getattr(response, 'text', '')[:300]}")
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return parse_proposed_action(content or "")
