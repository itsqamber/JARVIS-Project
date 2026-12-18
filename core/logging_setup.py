"""Logging for JARVIS: console + rotating log file, with secrets redacted."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from core.configuration import Settings

LOGGER_NAME = "jarvis"
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_MIN_SECRET_LENGTH = 6  # ignore very short values to avoid mangling normal text


class RedactFilter(logging.Filter):
    """Replace any known secret found in a log message with ***REDACTED***."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if s and len(s) >= _MIN_SECRET_LENGTH]

    def filter(self, record: logging.LogRecord) -> bool:
        if self._secrets:
            message = record.getMessage()
            if any(secret in message for secret in self._secrets):
                for secret in self._secrets:
                    message = message.replace(secret, "***REDACTED***")
                record.msg, record.args = message, ()
        return True  # always keep the record, just cleaned


def shutdown_logging() -> None:
    """Close and remove JARVIS log handlers (also releases the log file on Windows)."""
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


def setup_logging(settings: Settings) -> logging.Logger:
    """Create the 'jarvis' logger using the given settings."""
    shutdown_logging()  # avoids duplicate handlers if called twice
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.log_level)
    logger.propagate = False

    handlers: list[logging.Handler] = [logging.StreamHandler()]
    file_error = None
    try:
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                settings.logs_dir / "jarvis.log",
                maxBytes=1_000_000,
                backupCount=3,
                encoding="utf-8",
            )
        )
    except OSError as exc:
        file_error = exc

    redact = RedactFilter([settings.ai_api_key])
    for handler in handlers:
        handler.setFormatter(logging.Formatter(_FORMAT))
        handler.addFilter(redact)
        logger.addHandler(handler)

    if file_error:
        logger.warning("Log file unavailable (%s); logging to console only", file_error)
    return logger