"""Chat with JARVIS in the terminal.

  python chat.py            start chatting
  python chat.py --models   list model ids your provider offers
"""
from __future__ import annotations

import logging
import sys

from core import assistant
from core.ai_engine import AIError, create_provider
from core.assistant import Assistant
from core.configuration import load_settings
from core.logging_setup import setup_logging
from memory.store import MemoryStore


HELP = "Commands: /remember text, /memories, /forget N, /clear, /exit"


def _quiet_console() -> None:
    """Keep INFO lines out of the chat screen (they still go to logs\\jarvis.log)."""
    for handler in logging.getLogger("jarvis").handlers:
        if type(handler) is logging.StreamHandler:
            handler.setLevel(logging.WARNING)


def main(argv: list[str]) -> int:
    try:
        settings = load_settings()
        setup_logging(settings)
        _quiet_console()
        provider = create_provider(settings)
    except AIError as exc:
        print(f"Setup problem: {exc}")
        return 1

    if "--models" in argv:
        try:
            for name in provider.list_models():
                print(name)
        except AIError as exc:
            print(f"[Error] {exc}")
            return 1
        return 0

    assistant = Assistant(provider)
    store = MemoryStore(settings.data_dir / "jarvis.db")
    base_prompt = assistant.conversation.system_prompt

    def refresh_prompt() -> None:
        facts = [m["text"] for m in store.list_memories()]
        extra = "\nFacts the user asked you to remember:\n" + "\n".join(f"- {t}" for t in facts) if facts else ""
        assistant.conversation.system_prompt = base_prompt + extra

    refresh_prompt()
    print(f"JARVIS chat ({settings.ai_provider} / {settings.ai_model or 'no model set'}). {HELP}")
    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0
        if not text:
            continue
        if text == "/exit":
            print("Goodbye.")
            return 0
        if text.startswith("/remember "):
            try:
                print(f"Saved as memory #{store.add_memory(text[10:])}.")
                refresh_prompt()
            except ValueError as exc:
                print(exc)
            continue
        if text == "/memories":
            for m in store.list_memories():
                print(f"{m['id']}: {m['text']}")
            continue
        if text.startswith("/forget "):
            ok = text[8:].strip().isdigit() and store.forget(int(text[8:].strip()))
            print("Forgotten." if ok else "No memory with that number.")
            refresh_prompt()
            continue
        if text == "/clear":
            assistant.reset()
            print("Chat cleared.")
            continue
        try:
            print(f"\nJARVIS: {assistant.ask(text)}")
        except AIError as exc:
            print(f"\n[Error] {exc}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))