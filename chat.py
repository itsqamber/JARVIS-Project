"""Chat with JARVIS in the terminal.

  python chat.py            start chatting
  python chat.py --models   list model ids your provider offers
"""
from __future__ import annotations

import logging
import sys

from core.ai_engine import AIError, create_provider
from core.assistant import Assistant
from core.configuration import load_settings
from core.logging_setup import setup_logging

HELP = "Commands: /clear = forget this chat, /exit = quit"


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