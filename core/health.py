"""Startup health diagnostics for JARVIS."""
from __future__ import annotations

import importlib.util
import os
import platform
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class CheckItem:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class HealthReport:
    items: tuple[CheckItem, ...]

    @property
    def all_ok(self) -> bool:
        return all(item.ok for item in self.items)

    def format_text(self) -> str:
        lines = ["JARVIS Health Check"]
        for item in self.items:
            status = "OK  " if item.ok else "WARN"
            lines.append(f"[{status}] {item.name}: {item.detail}")
        overall = "PASS" if self.all_ok else "CHECK WARNINGS"
        lines.append(f"Overall: {overall}")
        return "\n".join(lines)


def _has_module(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def run_health_check(
    project_root: Path,
    db_path: Path | None = None,
    approved_dirs: Iterable[Path] = (),
) -> HealthReport:
    items: list[CheckItem] = []

    py_ver = platform.python_version()
    items.append(CheckItem("Python", True, f"{py_ver} ({platform.system()})"))

    env_file = Path(project_root) / ".env"
    items.append(
        CheckItem(
            ".env file",
            env_file.exists(),
            "found" if env_file.exists() else "missing (create .env for API keys)",
        )
    )

    api_key = (
        os.getenv("JARVIS_AI_API_KEY")
        or os.getenv("AI_API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    )
    items.append(
        CheckItem(
            "AI API key",
            bool(api_key.strip()),
            "configured" if api_key.strip() else "not set in environment",
        )
    )

    if db_path is not None:
        try:
            conn = sqlite3.connect(str(db_path))
            conn.execute("SELECT 1")
            conn.close()
            items.append(CheckItem("SQLite DB", True, str(db_path.name)))
        except Exception as exc:
            items.append(CheckItem("SQLite DB", False, type(exc).__name__))

    dirs = list(approved_dirs)
    if dirs:
        existing = sum(1 for d in dirs if Path(d).exists())
        items.append(
            CheckItem(
                "Approved dirs",
                existing == len(dirs),
                f"{existing}/{len(dirs)} accessible",
            )
        )

    optional_mods = (
        ("PySide6", "Desktop UI"),
        ("pyttsx3", "Offline TTS"),
        ("sounddevice", "Mic STT"),
        ("pypdf", "PDF read"),
        ("docx", "DOCX read/write"),
        ("duckduckgo_search", "Web search"),
    )
    available = [label for mod, label in optional_mods if _has_module(mod)]
    items.append(
        CheckItem(
            "Optional modules",
            True,
            ", ".join(available) if available else "none installed (core stdlib only)",
        )
    )

    return HealthReport(tuple(items))