"""Phase 2 tests - no internet or API key needed."""
import io
import json
import os
import urllib.error

import pytest

from core.ai_engine import AIError, OpenAICompatibleProvider, create_provider
from core.assistant import Assistant
from core.configuration import load_settings
from core.conversation import Conversation


class FakeProvider:
    def __init__(self, reply="Salam!", fail=False):
        self.reply, self.fail, self.sent = reply, fail, []

    def chat(self, messages):
        self.sent.append(messages)
        if self.fail:
            raise AIError("boom")
        return self.reply


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _settings(monkeypatch, tmp_path, **env):
    for name in list(os.environ):
        if name.startswith("JARVIS_"):
            monkeypatch.delenv(name)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return load_settings(tmp_path / "missing.env")


def test_conversation_trims_and_starts_with_user():
    conv = Conversation(max_messages=5)
    for i in range(10):
        conv.add_user(f"q{i}")
        conv.add_assistant(f"a{i}")
    msgs = conv.messages_for_api()
    assert msgs[0]["role"] == "system"
    assert msgs[1]["role"] == "user"
    assert len(msgs) <= 6


def test_assistant_remembers_earlier_messages():
    provider = FakeProvider()
    bot = Assistant(provider)
    bot.ask("my name is Ali")
    bot.ask("what is my name?")
    texts = [m["content"] for m in provider.sent[1]]
    assert "my name is Ali" in texts and "Salam!" in texts


def test_failed_call_does_not_pollute_history():
    bot = Assistant(FakeProvider(fail=True))
    with pytest.raises(AIError):
        bot.ask("hello")
    assert len(bot.conversation) == 0


def test_create_provider_checks_setup(monkeypatch, tmp_path):
    with pytest.raises(AIError):  # provider "none"
        create_provider(_settings(monkeypatch, tmp_path))
    with pytest.raises(AIError):  # gemini without a key
        create_provider(_settings(monkeypatch, tmp_path, JARVIS_AI_PROVIDER="gemini"))
    with pytest.raises(AIError):  # unknown provider name
        create_provider(_settings(monkeypatch, tmp_path, JARVIS_AI_PROVIDER="nonsense", JARVIS_AI_API_KEY="k" * 10))
    ok = create_provider(_settings(monkeypatch, tmp_path, JARVIS_AI_PROVIDER="ollama"))
    assert isinstance(ok, OpenAICompatibleProvider)


def test_provider_reply_and_error_mapping(monkeypatch):
    provider = OpenAICompatibleProvider("http://localhost:1/v1", "m", api_key="sk-secret-1234567890")
    good = {"choices": [{"message": {"content": "  Salam!  "}}]}
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=None: FakeResponse(good))
    assert provider.chat([{"role": "user", "content": "hi"}]) == "Salam!"

    def raise_429(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"quota"))

    monkeypatch.setattr("urllib.request.urlopen", raise_429)
    with pytest.raises(AIError) as err:
        provider.chat([{"role": "user", "content": "hi"}])
    assert "429" in str(err.value)
    assert "sk-secret" not in str(err.value)