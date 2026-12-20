"""AI engine: talks to any OpenAI-compatible chat service.

Works with Gemini, Groq, OpenAI, OpenRouter and Ollama. Only the Python
standard library is used, so nothing extra needs installing. The API key is
sent only in the request header and is never logged.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

from core.configuration import Settings

log = logging.getLogger("jarvis.ai")

USER_AGENT = "JARVIS/0.2"  # some services block Python's default user agent
PROVIDER_URLS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
}


class AIError(Exception):
    """Problem talking to the AI service. The message is safe to show the user."""


class AIProvider(ABC):
    @abstractmethod
    def chat(self, messages: list[dict[str, str]]) -> str:
        """Send chat messages and return the reply text."""


def _http_message(code: int) -> str:
    if code in (401, 403):
        return f"The AI service rejected the API key (error {code}). Check JARVIS_AI_API_KEY in .env."
    if code == 404:
        return "Model or address not found (error 404). Check JARVIS_AI_MODEL in .env."
    if code == 429:
        return "Rate limit or free daily quota reached (error 429). Wait a while and try again."
    if code >= 500:
        return f"The AI service is having problems (error {code}). Try again later."
    return f"The AI service refused the request (error {code}). Check JARVIS_AI_MODEL in .env."


def _body_snippet(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read(300).decode("utf-8", "replace")
    except Exception:  # only used for the log, never fail because of it
        return ""


class OpenAICompatibleProvider(AIProvider):
    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 40.0) -> None:
        self._base = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout

    def _call(self, path: str, payload: dict | None = None) -> dict:
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            self._base + path, data=data, headers=headers,
            method="POST" if payload is not None else "GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            log.warning("AI service returned HTTP %s: %s", exc.code, _body_snippet(exc))
            raise AIError(_http_message(exc.code)) from None
        except urllib.error.URLError as exc:
            log.warning("AI service unreachable: %s", getattr(exc, "reason", exc))
            raise AIError("Cannot reach the AI service. Check your internet connection.") from None
        except TimeoutError:
            raise AIError("The AI service took too long to answer. Try again.") from None
        except (OSError, ValueError):
            raise AIError("The AI service sent a reply JARVIS could not read.") from None

    def chat(self, messages: list[dict[str, str]]) -> str:
        if not self._model:
            raise AIError("No model chosen. Run: python chat.py --models  then put one id in JARVIS_AI_MODEL in .env")
        log.info("Sending %d messages to model %s", len(messages), self._model)
        data = self._call("/chat/completions", {"model": self._model, "messages": messages})
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise AIError("The AI service sent a reply JARVIS could not understand.") from None
        if not isinstance(text, str) or not text.strip():
            raise AIError("The AI service returned an empty reply. Try again.")
        return text.strip()

    def list_models(self) -> list[str]:
        data = self._call("/models")
        try:
            return sorted(str(item["id"]).removeprefix("models/") for item in data["data"])
        except (KeyError, TypeError):
            raise AIError("The AI service sent a model list JARVIS could not understand.") from None


def create_provider(settings: Settings) -> OpenAICompatibleProvider:
    name = settings.ai_provider
    if name in ("", "none"):
        raise AIError("No AI provider set. Put JARVIS_AI_PROVIDER=gemini (or groq, openai, openrouter, ollama) in .env")
    base_url = PROVIDER_URLS.get(name)
    if base_url is None:
        raise AIError(f"Unknown provider '{name}'. Choose one of: {', '.join(PROVIDER_URLS)}.")
    if name != "ollama" and not settings.ai_api_key:
        raise AIError(f"JARVIS_AI_API_KEY is empty in .env. The '{name}' provider needs an API key.")
    return OpenAICompatibleProvider(base_url, settings.ai_model, settings.ai_api_key)