"""Google Gemini language model provider for ArsiDesk using the google-genai SDK."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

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
        model: Optional[str] = None,
        client: Optional[Any] = None,
        temperature: float = 0.2,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_GEMINI_MODEL", "gemini-3.5-flash-lite")
        self._client = client
        self.temperature = temperature

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client()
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
        config: Dict[str, Any] = {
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

        response = self.client.models.generate_content(
            model=self.model,
            contents=user_content,
            config=cfg,
        )
        return parse_proposed_action(response.text or "")
