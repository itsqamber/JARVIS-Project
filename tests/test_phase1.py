"""Phase 1 smoke tests."""
import os

from core.configuration import PROJECT_ROOT, load_settings
from core.logging_setup import setup_logging, shutdown_logging

FAKE_KEY = "sk-test-1234567890"


def _clear_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("JARVIS_"):
            monkeypatch.delenv(name)


def test_defaults(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    s = load_settings(tmp_path / "missing.env")
    assert s.log_level == "INFO"
    assert s.ai_provider == "none"
    assert s.approved_dirs == (s.data_dir,)


def test_api_key_is_hidden(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.setenv("JARVIS_AI_API_KEY", FAKE_KEY)
    s = load_settings(tmp_path / "missing.env")
    assert s.ai_api_key == FAKE_KEY
    assert FAKE_KEY not in repr(s)
    assert FAKE_KEY not in str(s.safe_summary())


def test_logging_redacts_secret(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.setenv("JARVIS_AI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("JARVIS_LOGS_DIR", str(tmp_path / "logs"))
    s = load_settings(tmp_path / "missing.env")
    log = setup_logging(s)
    log.info("leak test: %s", FAKE_KEY)
    shutdown_logging()
    text = (tmp_path / "logs" / "jarvis.log").read_text(encoding="utf-8")
    assert FAKE_KEY not in text
    assert "REDACTED" in text


def test_project_structure():
    for name in ["core", "voice", "memory", "tools", "security",
                 "interface", "hardware", "plugins", "tests", "data", "logs", "assets"]:
        assert (PROJECT_ROOT / name).is_dir(), f"missing folder: {name}"