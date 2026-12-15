"""Model provider router selecting OpenAI, Gemini, Anthropic, Groq, or OpenRouter."""

from __future__ import annotations

import os

from arsidesk.llm.anthropic import AnthropicProvider
from arsidesk.llm.base import LLMProvider
from arsidesk.llm.gemini import GeminiProvider
from arsidesk.llm.groq import GroqProvider
from arsidesk.llm.openai import OpenAIProvider
from arsidesk.llm.openrouter import OpenRouterProvider
from arsidesk.storage.secrets import get_provider_api_key


class LLMRouter:
    """Routes planning requests to the configured LLMProvider."""

    def __init__(
        self,
        providers: dict[str, LLMProvider] | None = None,
        default_provider: str | None = None,
    ) -> None:
        self._providers: dict[str, LLMProvider] = dict(providers or {})
        self.default_provider = (
            default_provider or os.getenv("ARSIDESK_LLM_PROVIDER", "groq")
        ).casefold()

    @classmethod
    def with_defaults(cls, default_provider: str | None = None) -> LLMRouter:
        """Create a router pre-registered with default providers and stored API keys."""
        return cls(
            providers={
                "openai": OpenAIProvider(api_key=get_provider_api_key("openai")),
                "gemini": GeminiProvider(api_key=get_provider_api_key("gemini")),
                "anthropic": AnthropicProvider(api_key=get_provider_api_key("anthropic")),
                "groq": GroqProvider(api_key=get_provider_api_key("groq")),
                "openrouter": OpenRouterProvider(api_key=get_provider_api_key("openrouter")),
            },
            default_provider=default_provider,
        )

    def register(self, name: str, provider: LLMProvider) -> None:
        self._providers[name.casefold()] = provider

    def get(self, name: str | None = None) -> LLMProvider:
        key = (name or self.default_provider).casefold()
        if key not in self._providers:
            raise KeyError(
                f"LLM provider {key!r} is not registered. Available: {sorted(self._providers)}"
            )
        return self._providers[key]
