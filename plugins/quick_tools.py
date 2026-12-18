"""Sample JARVIS plugin: lightweight text stats, token/word estimate, and UTC/ISO timestamp."""
from __future__ import annotations

from datetime import datetime, timezone

from security.permissions import Risk
from tools.registry import ToolRegistry


def _text_stats(text: str) -> str:
    cleaned = str(text or "")
    words = cleaned.split()
    lines = cleaned.splitlines()
    est_tokens = max(1, round(len(cleaned) / 4)) if cleaned.strip() else 0
    return (
        f"chars={len(cleaned)}, words={len(words)}, "
        f"lines={len(lines)}, est_tokens={est_tokens}"
    )


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def register(registry: ToolRegistry) -> None:
    registry.register(
        "quick_text_stats",
        "Return char, word, line, and estimated token counts for text.",
        Risk.LOW,
        _text_stats,
    )
    registry.register(
        "quick_utc_now",
        "Return current UTC ISO-8601 timestamp.",
        Risk.LOW,
        _utc_timestamp,
    )