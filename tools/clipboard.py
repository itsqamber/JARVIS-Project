"""Smart Clipboard: safe read/write and AI prompt builders for copied text."""
from __future__ import annotations

from security.permissions import Risk
from tools.registry import ToolError, ToolRegistry

MAX_CLIPBOARD_CHARS = 8_000


def read_clipboard() -> str:
    """Read text from the system clipboard using pyperclip or tkinter fallback."""
    try:
        import pyperclip  # type: ignore[import-not-found]

        return str(pyperclip.paste() or "")[:MAX_CLIPBOARD_CHARS]
    except Exception:
        pass

    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        try:
            text = root.clipboard_get()
        finally:
            root.destroy()
        return str(text or "")[:MAX_CLIPBOARD_CHARS]
    except Exception as exc:
        raise ToolError(f"Could not read clipboard: {type(exc).__name__}") from exc


def write_clipboard(text: str) -> str:
    """Write text to the system clipboard."""
    payload = str(text or "")
    try:
        import pyperclip  # type: ignore[import-not-found]

        pyperclip.copy(payload)
        return f"Copied {len(payload)} chars to clipboard."
    except Exception:
        pass

    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        try:
            root.clipboard_clear()
            root.clipboard_append(payload)
            root.update()
        finally:
            root.destroy()
        return f"Copied {len(payload)} chars to clipboard."
    except Exception as exc:
        raise ToolError(f"Could not write clipboard: {type(exc).__name__}") from exc


def build_clipboard_prompt(action: str, text: str, target_language: str = "Urdu") -> str:
    """Build a clean, concise AI prompt for smart clipboard actions."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ToolError("Clipboard text is empty.")

    mode = (action or "").strip().lower()
    if mode == "translate":
        return f"Translate the following text clearly into {target_language}. Preserve meaning and tone:\n\n{cleaned}"
    if mode == "summarize":
        return f"Summarize the following text into concise bullet points:\n\n{cleaned}"
    if mode == "improve":
        return f"Improve grammar, clarity, and tone of the following text without changing its meaning:\n\n{cleaned}"
    raise ToolError("Action must be one of: translate, summarize, improve.")


def register_clipboard_tools(registry: ToolRegistry) -> None:
    def _clip_read() -> str:
        return read_clipboard()

    def _clip_write(text: str) -> str:
        return write_clipboard(text)

    def _clip_prompt(action: str, target_language: str = "Urdu") -> str:
        return build_clipboard_prompt(action, read_clipboard(), target_language=target_language)

    registry.register("clipboard_read", "Read current text from clipboard.", Risk.LOW, _clip_read)
    registry.register("clipboard_write", "Copy text to clipboard.", Risk.MEDIUM, _clip_write)
    registry.register("clipboard_prepare", "Prepare translate/summarize/improve prompt from clipboard.", Risk.LOW, _clip_prompt)