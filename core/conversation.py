"""Short-term chat memory, kept in RAM only (long-term memory comes in Phase 3)."""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_SYSTEM_PROMPT = (
    "You are JARVIS, a helpful personal AI assistant. Be concise and clear. "
    "Reply in the language the user writes in (English, Urdu or Roman Urdu). "
    "You can only chat right now: never claim you opened an app, saved a file, "
    "searched the web or did any other action."
)


@dataclass(frozen=True)
class Message:
    role: str  # "user" or "assistant"
    content: str


class Conversation:
    def __init__(self, system_prompt: str = DEFAULT_SYSTEM_PROMPT, max_messages: int = 20) -> None:
        self.system_prompt = system_prompt
        self.max_messages = max(2, max_messages)
        self._messages: list[Message] = []

    def __len__(self) -> int:
        return len(self._messages)

    def add_user(self, text: str) -> None:
        self._messages.append(Message("user", text))

    def add_assistant(self, text: str) -> None:
        self._messages.append(Message("assistant", text))

    def remove_last(self) -> None:
        if self._messages:
            self._messages.pop()

    def clear(self) -> None:
        self._messages.clear()

    def messages_for_api(self) -> list[dict[str, str]]:
        """System prompt + the most recent messages, always starting with a user message."""
        recent = self._messages[-self.max_messages:]
        if recent and recent[0].role == "assistant":
            recent = recent[1:]
        return [{"role": "system", "content": self.system_prompt}] + [
            {"role": m.role, "content": m.content} for m in recent
        ]