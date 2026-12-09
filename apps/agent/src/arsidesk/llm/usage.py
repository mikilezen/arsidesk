"""Lightweight LLM call and token usage tracker."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class ProviderUsage:
    calls: int = 0
    failures: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class UsageTracker:
    """Tracks per-provider LLM calls, failures, and token usage."""

    by_provider: Dict[str, ProviderUsage] = field(default_factory=dict)

    def record_success(
        self,
        provider: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        entry = self.by_provider.setdefault(provider.casefold(), ProviderUsage())
        entry.calls += 1
        entry.input_tokens += max(0, int(input_tokens))
        entry.output_tokens += max(0, int(output_tokens))

    def record_failure(self, provider: str) -> None:
        entry = self.by_provider.setdefault(provider.casefold(), ProviderUsage())
        entry.calls += 1
        entry.failures += 1

    def summary(self) -> Dict[str, Dict[str, int]]:
        return {
            name: {
                "calls": u.calls,
                "failures": u.failures,
                "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
            }
            for name, u in self.by_provider.items()
        }
