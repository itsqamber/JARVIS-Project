"""JARVIS unified entry point (Phase 10: config, logging, health check, plugins, CLI, UI)."""
from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path

from core.configuration import APP_NAME, load_settings
from core.health import run_health_check
from core.logging_setup import setup_logging
from core.plugins import load_plugins
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools.registry import ToolRegistry

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent


def _cmd_check(settings, log) -> int:
    log.info("%s v%s starting", APP_NAME, VERSION)
    log.info("Python %s on %s", platform.python_version(), platform.system())
    for key, value in settings.safe_summary().items():
        log.info("config %s = %s", key, value)

    data_dir = ROOT / "data"
    db_path = data_dir / "jarvis.db" if data_dir.exists() else None
    report = run_health_check(ROOT, db_path=db_path, approved_dirs=(data_dir,))
    print(f"{APP_NAME} v{VERSION}")
    print(report.format_text())
    print(f"Log file: {settings.logs_dir / 'jarvis.log'}")
    return 0


def _cmd_plugins() -> int:
    store = MemoryStore(":memory:")
    reg = ToolRegistry(AuditLog(store), EmergencyStop())
    reports = load_plugins(ROOT / "plugins", reg)
    if not reports:
        print("No plugins found in plugins/.")
    else:
        for r in reports:
            status = "LOADED" if r.loaded else "SKIPPED"
            print(f"[{status}] {r.name}: {r.detail}")
    store.close()
    return 0


def _cmd_cli() -> int:
    import chat

    if hasattr(chat, "main"):
        chat.main()
        return 0
    print("CLI chat entry point not found in chat.py.")
    return 1


def _cmd_ui() -> int:
    from interface import app

    if hasattr(app, "main"):
        app.main()
        return 0
    print("Desktop UI entry point not found in interface.app.")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="JARVIS Personal AI Assistant")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Run startup health diagnostics.")
    group.add_argument("--plugins", action="store_true", help="List and validate plugins.")
    group.add_argument("--cli", action="store_true", help="Launch terminal chat.")
    group.add_argument("--ui", action="store_true", help="Launch PySide6 desktop UI.")
    group.add_argument("--hud", action="store_true", help="Launch animated JARVIS Holographic HUD.")
    group.add_argument("--web", action="store_true", help="Launch the browser chat (localhost only).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.plugins:
        return _cmd_plugins()
    if args.ui:
        return _cmd_ui()
    if args.cli:
        return _cmd_cli()
    if args.hud:
        from interface.jarvis_hud import run_hud
        return run_hud()
    if args.web:
        from interface.web_hud import main as run_web_chat
        return run_web_chat([])
    try:
        settings = load_settings()
        log = setup_logging(settings)
    except Exception as exc:
        print(f"JARVIS could not start: {exc}")
        return 1

    return _cmd_check(settings, log)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))