"""NVIDIA NIM language model provider for ArsiDesk."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx

from arsidesk.agent.schemas import ProposedAction
from arsidesk.llm.base import (
    LLMProvider,
    build_planner_user_message,
    parse_proposed_action,
)


class NvidiaProvider(LLMProvider):
    """Calls NVIDIA NIM chat completions API and parses ProposedAction."""

    name = "nvidia"
    invoke_url = "https://integrate.api.nvidia.com/v1/chat/completions"

    def __init__(
        self,
        *,
        model: str | None = None,
        api_key: str | None = None,
        client: Any | None = None,
        temperature: float = 1.0,
        top_p: float = 0.95,
        max_tokens: int | None = None,
        seed: int = 0,
        stream: bool = True,
        timeout: float | None = None,
        max_retries: int | None = None,
        retry_delay: float = 1.0,
    ) -> None:
        self.model = model or os.getenv("ARSIDESK_NVIDIA_MODEL", "minimaxai/minimax-m3.1-flash")
        self._api_key = api_key
        self._client = client
        self.temperature = temperature
        self.top_p = top_p
        self.max_tokens = (
            max_tokens
            if max_tokens is not None
            else int(os.getenv("ARSIDESK_NVIDIA_MAX_TOKENS", "16384"))
        )
        self.seed = seed
        self.stream = stream
        self.timeout = timeout if timeout is not None else float(os.getenv("ARSIDESK_LLM_TIMEOUT", "60"))
        self.max_retries = max(
            0,
            max_retries
            if max_retries is not None
            else int(os.getenv("ARSIDESK_NVIDIA_MAX_RETRIES", "2")),
        )
        self.retry_delay = retry_delay

    @property
    def api_key(self) -> str:
        value = self._api_key or os.getenv("NVIDIA_API_KEY", "")
        if not value:
            raise ValueError("NVIDIA_API_KEY is not set.")
        return value

    def _collect_stream(self, response: Any) -> str:
        parts: list[str] = []
        for raw_line in response.iter_lines():
            if not raw_line:
                continue
            line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else str(raw_line)
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            content = delta.get("content")
            if content:
                parts.append(content)
        return "".join(parts)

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
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_content})

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "text/event-stream" if self.stream else "application/json",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "seed": self.seed,
            "stream": self.stream,
            "temperature": self.temperature,
            "top_p": self.top_p,
        }

        def _send_once() -> ProposedAction:
            if self._client is not None:
                if self.stream and hasattr(self._client, "stream"):
                    with self._client.stream("POST", self.invoke_url, headers=headers, json=payload) as response:
                        if getattr(response, "status_code", 200) >= 400:
                            raise RuntimeError(
                                f"NVIDIA API {response.status_code}: {getattr(response, 'text', '')[:300]}"
                            )
                        response.raise_for_status()
                        return parse_proposed_action(self._collect_stream(response))
                response = self._client.post(self.invoke_url, headers=headers, json=payload)
                if getattr(response, "status_code", 200) >= 400:
                    raise RuntimeError(
                        f"NVIDIA API {response.status_code}: {getattr(response, 'text', '')[:300]}"
                    )
                response.raise_for_status()
                if self.stream:
                    return parse_proposed_action(self._collect_stream(response))
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return parse_proposed_action(content or "")

            http_timeout = httpx.Timeout(
                connect=min(15.0, self.timeout),
                read=self.timeout,
                write=min(30.0, self.timeout),
                pool=min(15.0, self.timeout),
            )
            with httpx.Client(timeout=http_timeout) as client:
                if self.stream:
                    with client.stream("POST", self.invoke_url, headers=headers, json=payload) as response:
                        if response.status_code >= 400:
                            body = response.read().decode("utf-8", errors="replace")
                            raise RuntimeError(f"NVIDIA API {response.status_code}: {body[:300]}")
                        response.raise_for_status()
                        return parse_proposed_action(self._collect_stream(response))
                response = client.post(self.invoke_url, headers=headers, json=payload)
                if response.status_code >= 400:
                    raise RuntimeError(f"NVIDIA API {response.status_code}: {response.text[:300]}")
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return parse_proposed_action(content or "")

        for attempt in range(self.max_retries + 1):
            try:
                return _send_once()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    raise RuntimeError(
                        f"NVIDIA API request to '{self.model}' failed after {attempt + 1} "
                        f"attempt(s) (timeout={self.timeout}s): {exc}"
                    ) from exc
                time.sleep(self.retry_delay * (2**attempt))

        raise RuntimeError("Unreachable: NVIDIA retry loop exited without returning or raising.")
