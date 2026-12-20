"""A more reliable and smarter AI provider.

- retries short network problems and server hiccups,
- moves to a backup model when a model is rate limited or gone,
- can use a stronger model for hard requests (websites, code, long analysis).

Set these in .env (all optional):
  JARVIS_AI_STRONG_MODEL=...    used for hard requests
  JARVIS_AI_FALLBACK_MODEL=...  used when the main model fails
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable

from core.ai_engine import AIError

log = logging.getLogger("jarvis.smart")

HARD_WORDS = (
    "website", "webpage", "landing", "widget", "code", "script", "program", "algorithm", "debug",
    "compare", "analy", "research", "essay", "report", "strategy", "business plan", "step by step",
    "in detail", "design", "game", "calculator app", "dashboard",
)
LONG_REQUEST = 350


def is_hard(text: str) -> bool:
    lowered = text.lower()
    return len(text) > LONG_REQUEST or "```" in text or any(word in lowered for word in HARD_WORDS)


def classify(message: str) -> str:
    """Turn an AIError message from core.ai_engine into a kind of problem."""
    low = message.lower()
    if "rejected the api key" in low:
        return "auth"
    if "rate limit" in low:
        return "rate"
    if "model or address not found" in low or "refused the request" in low or "no model chosen" in low:
        return "model"
    return "transient"  # cannot reach, took too long, server problems, unreadable or empty reply


def _model_name(provider: Any) -> str:
    return str(getattr(provider, "_model", "") or getattr(provider, "model", "") or "model")


class SmartProvider:
    def __init__(self, fast: Any, strong: Any = None, fallback: Any = None, retries: int = 2,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.fast, self.strong, self.fallback = fast, strong, fallback
        self.retries, self._sleep = retries, sleep
        self.last_model = ""
        self._sticky = fast

    def _pick(self, messages: list[dict[str, str]]) -> Any:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        if last.startswith("Tool results:"):
            return self._sticky  # keep the same model while one request is being worked on
        self._sticky = self.strong if (self.strong is not None and is_hard(last)) else self.fast
        return self._sticky

    def _chain(self, primary: Any) -> list[Any]:
        chain: list[Any] = [primary]
        for extra in (self.fast, self.fallback):
            if extra is not None and all(extra is not item for item in chain):
                chain.append(extra)
        return chain

    def chat(self, messages: list[dict[str, str]]) -> str:
        chain = self._chain(self._pick(messages))
        last_error: AIError | None = None
        tried: list[str] = []
        for position, provider in enumerate(chain):
            tried.append(_model_name(provider))
            attempts = self.retries + 1
            for attempt in range(attempts):
                try:
                    reply = provider.chat(messages)
                except AIError as exc:
                    last_error = exc
                    kind = classify(str(exc))
                    if kind == "auth":
                        raise
                    if kind == "model":
                        break  # this model cannot help: try the next one
                    if kind == "rate":
                        if position + 1 < len(chain):
                            break  # another model has its own quota
                        if attempt + 1 < attempts:
                            self._sleep(6.0)
                        continue
                    if attempt + 1 < attempts:  # transient problem: wait a little and try again
                        self._sleep(1.5 * (attempt + 1) ** 2)
                    continue
                self.last_model = _model_name(provider)
                if position or attempt:
                    log.info("AI answered with %s (after %d earlier problem(s))", self.last_model, position + attempt)
                return reply
        assert last_error is not None
        raise AIError(f"{last_error} (tried: {', '.join(dict.fromkeys(tried))})")


def build_smart_provider(settings: Any) -> SmartProvider:
    """Build the provider from settings and the optional JARVIS_AI_STRONG_MODEL / JARVIS_AI_FALLBACK_MODEL."""
    from core.ai_engine import PROVIDER_URLS, OpenAICompatibleProvider, create_provider

    base = create_provider(settings)  # raises AIError with a clear message when setup is wrong

    def make(env_name: str) -> Any:
        model = os.getenv(env_name, "").strip()
        if not model or model == settings.ai_model:
            return None
        return OpenAICompatibleProvider(PROVIDER_URLS[settings.ai_provider], model, settings.ai_api_key)

    return SmartProvider(base, make("JARVIS_AI_STRONG_MODEL"), make("JARVIS_AI_FALLBACK_MODEL"))
