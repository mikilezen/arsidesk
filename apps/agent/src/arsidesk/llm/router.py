"""Model provider router selecting OpenAI, Gemini, or Groq."""

from __future__ import annotations

import os
from typing import Dict, Optional

from arsidesk.llm.base import LLMProvider
from arsidesk.llm.cloudflare import CloudflareProvider
from arsidesk.llm.gemini import GeminiProvider
from arsidesk.llm.groq import GroqProvider
from arsidesk.llm.openai import OpenAIProvider
from arsidesk.llm.openrouter import OpenRouterProvider


class LLMRouter:
    """Routes planning requests to the configured LLMProvider."""

    def __init__(
        self,
        providers: Optional[Dict[str, LLMProvider]] = None,
        default_provider: Optional[str] = None,
    ) -> None:
        self._providers: Dict[str, LLMProvider] = dict(providers or {})
        self.default_provider = (
            default_provider or os.getenv("ARSIDESK_LLM_PROVIDER", "groq")
        ).casefold()

    @classmethod
    def with_defaults(cls, default_provider: Optional[str] = None) -> "LLMRouter":
        """Create a router pre-registered with OpenAI, Gemini, and Groq providers."""
        return cls(
            providers={
                "openai": OpenAIProvider(),
                "gemini": GeminiProvider(),
                "groq": GroqProvider(),
                "cloudflare": CloudflareProvider(),
                "openrouter": OpenRouterProvider(),
            },
            default_provider=default_provider,
        )

    def register(self, name: str, provider: LLMProvider) -> None:
        self._providers[name.casefold()] = provider

    def get(self, name: Optional[str] = None) -> LLMProvider:
        key = (name or self.default_provider).casefold()
        if key not in self._providers:
            raise KeyError(
                f"LLM provider {key!r} is not registered. Available: {sorted(self._providers)}"
            )
        return self._providers[key]
