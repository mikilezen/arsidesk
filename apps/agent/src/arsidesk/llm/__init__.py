"""LLM provider interfaces and router for OpenAI, Gemini, Anthropic, Groq, and OpenRouter."""

from arsidesk.llm.anthropic import AnthropicProvider
from arsidesk.llm.base import (
    PROPOSED_ACTION_JSON_SCHEMA,
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)
from arsidesk.llm.gemini import GeminiProvider
from arsidesk.llm.groq import GroqProvider
from arsidesk.llm.openai import OpenAIProvider
from arsidesk.llm.openrouter import OpenRouterProvider
from arsidesk.llm.router import LLMRouter

__all__ = [
    "PROPOSED_ACTION_JSON_SCHEMA",
    "AnthropicProvider",
    "GeminiProvider",
    "GroqProvider",
    "LLMProvider",
    "LLMRouter",
    "OpenAIProvider",
    "OpenRouterProvider",
    "build_planner_user_message",
    "parse_proposed_action",
]
