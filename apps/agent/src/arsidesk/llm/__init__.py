"""LLM provider interfaces and router for OpenAI, Gemini, and Groq."""

from arsidesk.llm.base import (
    PROPOSED_ACTION_JSON_SCHEMA,
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)
from arsidesk.llm.gemini import GeminiProvider
from arsidesk.llm.groq import GroqProvider
from arsidesk.llm.nvidia import NvidiaProvider
from arsidesk.llm.openai import OpenAIProvider
from arsidesk.llm.openrouter import OpenRouterProvider
from arsidesk.llm.router import LLMRouter

__all__ = [
    "PROPOSED_ACTION_JSON_SCHEMA",
    "GeminiProvider",
    "GroqProvider",
    "LLMProvider",
    "LLMRouter",
    "NvidiaProvider",
    "OpenAIProvider",
    "OpenRouterProvider",
    "build_planner_user_message",
    "parse_proposed_action",
]
