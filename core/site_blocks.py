"""Website blocks written by the AI.

Preferred format (easy for an AI to write, no JSON escaping):

    ```site:my-widget
    === index.html
    <!DOCTYPE html>...
    === style.css
    body { ... }
    ```

A block without "=== file" lines is treated as a single index.html.
A plain ```html block that contains a full page is also accepted as a preview.
"""
from __future__ import annotations

import re
from typing import Callable

_BLOCK = re.compile(r"```site:([A-Za-z0-9][A-Za-z0-9 _-]{0,39})[ \t]*\r?\n(.*?)```", re.DOTALL)
_FILE = re.compile(r"^===[ \t]*([A-Za-z0-9_./-]{1,80})[ \t]*\r?$", re.MULTILINE)
_HTML_FENCE = re.compile(r"```html[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
_TITLE = re.compile(r"<title>(.*?)</title>", re.DOTALL | re.IGNORECASE)


def _split_files(body: str) -> dict[str, str]:
    marks = list(_FILE.finditer(body))
    if not marks:
        text = body.strip("\n")
        return {"index.html": text} if text.strip() else {}
    files: dict[str, str] = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        content = body[mark.end():end].strip("\n")
        if content.strip():
            files[mark.group(1)] = content
    return files


def parse_site_blocks(text: str) -> list[tuple[str, dict[str, str]]]:
    return [(m.group(1).strip(), _split_files(m.group(2))) for m in _BLOCK.finditer(text)]


def strip_site_blocks(text: str, note: Callable[[str, dict[str, str]], str]) -> str:
    def replace(match: re.Match[str]) -> str:
        files = _split_files(match.group(2))
        return note(match.group(1).strip(), files) if files else ""

    return _BLOCK.sub(replace, text)


def html_fallback(text: str) -> tuple[str, dict[str, str]] | None:
    """A normal ```html code block holding a whole page becomes a preview too."""
    for match in _HTML_FENCE.finditer(text):
        code = match.group(1).strip("\n")
        lowered = code.lower()
        if "<html" in lowered or "<!doctype" in lowered:
            title = _TITLE.search(code)
            name = (title.group(1).strip() if title else "") or "preview"
            return name[:40], {"index.html": code}
    return None
