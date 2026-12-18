"""Phase 10 tests: health diagnostics and unified main.py launcher."""
from core.health import run_health_check
import main as jarvis_main


def test_health_check_reports_python_and_env(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("GEMINI_API_KEY=test-key\n", encoding="utf-8")
    approved = tmp_path / "data"
    approved.mkdir()
    db_file = approved / "jarvis.db"

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    report = run_health_check(tmp_path, db_path=db_file, approved_dirs=(approved,))
    text = report.format_text()

    assert "JARVIS Health Check" in text
    assert "[OK  ] Python" in text
    assert "[OK  ] .env file" in text
    assert "[OK  ] AI API key" in text
    assert "[OK  ] SQLite DB" in text


def test_main_cli_check_and_plugins(capsys):
    assert jarvis_main.main(["--check"]) == 0
    out_check = capsys.readouterr().out
    assert "JARVIS Health Check" in out_check

    assert jarvis_main.main(["--plugins"]) == 0
    out_plugins = capsys.readouterr().out
    assert jarvis_main.main(["--plugins"]) == 0
    out_plugins = capsys.readouterr().out.lower()
    assert ("plugins" in out_plugins) or ("loaded" in out_plugins)