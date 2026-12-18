"""The assistant: connects the AI provider with the conversation memory."""
from __future__ import annotations

from typing import Protocol

from core.ai_engine import AIError
from core.conversation import Conversation


class ChatProvider(Protocol):
    def chat(self, messages: list[dict[str, str]]) -> str: ...


class Assistant:
    def __init__(self, provider: ChatProvider, conversation: Conversation | None = None) -> None:
        self._provider = provider
        self.conversation = conversation or Conversation()

    def ask(self, text: str) -> str:
        """Send one user message and return JARVIS's reply. Raises AIError on failure."""
        self.conversation.add_user(text)
        try:
            reply = self._provider.chat(self.conversation.messages_for_api())
        except AIError:
            self.conversation.remove_last()  # keep history clean if the call failed
            raise
        self.conversation.add_assistant(reply)
        return reply

    def reset(self) -> None:
        self.conversation.clear()