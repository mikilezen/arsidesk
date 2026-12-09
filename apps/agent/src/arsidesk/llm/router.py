"""Model provider router selecting OpenAI or Gemini."""

from __future__ import annotations

import os
from typing import Dict, Optional

from arsidesk.llm.base import LLMProvider


class LLMRouter:
    """Routes planning requests to the configured LLMProvider."""

    def __init__(
        self,
        providers: Optional[Dict[str, LLMProvider]] = None,
        default_provider: Optional[str] = None,
    ) -> None:
        self._providers: Dict[str, LLMProvider] = dict(providers or {})
        self.default_provider = (
            default_provider or os.getenv("ARSIDESK_LLM_PROVIDER", "gemini")
        ).casefold()

    def register(self, name: str, provider: LLMProvider) -> None:
        self._providers[name.casefold()] = provider

    def get(self, name: Optional[str] = None) -> LLMProvider:
        key = (name or self.default_provider).casefold()
        if key not in self._providers:
            raise KeyError(
                f"LLM provider {key!r} is not registered. Available: {sorted(self._providers)}"
            )
        return self._providers[key]
