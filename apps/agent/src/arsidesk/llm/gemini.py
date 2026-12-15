"""Google Gemini language model provider for ArsiDesk using the google-genai SDK."""

from __future__ import annotations

import os
import time
from typing import Any

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    PROPOSED_ACTION_JSON_SCHEMA,
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class GeminiProvider(LLMProvider):
    """Calls Gemini models via google.genai with JSON schema enforcement."""

    name = "gemini"

    def __init__(
        self,
        *,
        model: str | None = None,
        api_key: str | None = None,
        client: Any | None = None,
        temperature: float = 0.2,
        max_retries: int | None = None,
        retry_delay: float = 1.0,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_GEMINI_MODEL", "gemini-4-hydrogen")
        self._api_key = api_key
        self._client = client
        self.temperature = temperature
        self.max_retries = (
            max_retries
            if max_retries is not None
            else int(os.getenv("ARSIDESK_GEMINI_MAX_RETRIES", "2"))
        )
        self.retry_delay = retry_delay

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            kwargs: dict[str, Any] = {}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = genai.Client(**kwargs)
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
        config: dict[str, Any] = {
            "response_mime_type": "application/json",
            "response_json_schema": PROPOSED_ACTION_JSON_SCHEMA,
            "temperature": self.temperature,
        }
        if system_prompt:
            config["system_instruction"] = system_prompt

        try:
            from google.genai import types

            cfg: Any = types.GenerateContentConfig(**config)
        except ImportError:
            cfg = config

        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=user_content,
                    config=cfg,
                )
                return parse_proposed_action(response.text or "")
            except Exception as exc:
                status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                is_transient = status_code in {429, 500, 502, 503, 504} or "503" in str(exc)
                if not is_transient or attempt >= self.max_retries:
                    raise
                time.sleep(self.retry_delay * (2**attempt))

        raise RuntimeError("Unreachable: Gemini retry loop exited without returning or raising.")
