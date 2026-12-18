"""Load JARVIS settings from environment variables and the optional .env file.

Secrets (API keys) stay in memory and are never printed or logged.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "JARVIS"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
_VALID_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _env(name: str, default: str = "") -> str:
    """Read an env variable; empty values count as 'not set'."""
    return (os.getenv(name) or "").strip() or default


def _resolve_dir(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


@dataclass(frozen=True)
class Settings:
    log_level: str
    ai_provider: str
    ai_model: str
    data_dir: Path
    logs_dir: Path
    approved_dirs: tuple[Path, ...]
    ai_api_key: str = field(default="", repr=False)  # repr=False hides it

    def safe_summary(self) -> dict[str, str]:
        """Settings as text, with the API key replaced by set / not set."""
        return {
            "log_level": self.log_level,
            "ai_provider": self.ai_provider,
            "ai_model": self.ai_model or "(not set)",
            "ai_api_key": "set" if self.ai_api_key else "not set",
            "data_dir": str(self.data_dir),
            "logs_dir": str(self.logs_dir),
            "approved_dirs": "; ".join(str(p) for p in self.approved_dirs),
        }


def load_settings(env_file: Path | None = None) -> Settings:
    """Build Settings. Real environment variables win over the .env file."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)

    level = _env("JARVIS_LOG_LEVEL", "INFO").upper()
    if level not in _VALID_LEVELS:
        level = "INFO"

    data_dir = _resolve_dir(_env("JARVIS_DATA_DIR", "data"))
    logs_dir = _resolve_dir(_env("JARVIS_LOGS_DIR", "logs"))
    approved = tuple(
        _resolve_dir(p) for p in _env("JARVIS_APPROVED_DIRS").split(";") if p.strip()
    ) or (data_dir,)

    return Settings(
        log_level=level,
        ai_provider=_env("JARVIS_AI_PROVIDER", "none").lower(),
        ai_model=_env("JARVIS_AI_MODEL"),
        data_dir=data_dir,
        logs_dir=logs_dir,
        approved_dirs=approved,
        ai_api_key=_env("JARVIS_AI_API_KEY"),
    )