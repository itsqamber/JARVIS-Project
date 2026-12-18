"""JARVIS entry point. Phase 1: startup self-check only (no AI yet)."""
from __future__ import annotations

import platform

from core.configuration import APP_NAME, load_settings
from core.logging_setup import setup_logging

VERSION = "0.1.0"


def main() -> int:
    try:
        settings = load_settings()
        log = setup_logging(settings)
    except Exception as exc:  # fail with a clear message instead of a traceback
        print(f"JARVIS could not start: {exc}")
        return 1

    log.info("%s v%s starting", APP_NAME, VERSION)
    log.info("Python %s on %s", platform.python_version(), platform.system())
    for key, value in settings.safe_summary().items():
        log.info("config %s = %s", key, value)
    print(f"{APP_NAME} v{VERSION} - Phase 1 foundation OK")
    print(f"Log file: {settings.logs_dir / 'jarvis.log'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())