"""Structured-ish logging that redacts credentials before anything is written."""

import logging
from logging.handlers import RotatingFileHandler

from app.core.config import get_settings
from app.core.redaction import redact_text

_configured = False


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def configure_logging() -> None:
    global _configured
    if _configured:
        return
    settings = get_settings()
    formatter = RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    root = logging.getLogger()
    if not root.handlers:
        root.setLevel(logging.INFO)
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        root.addHandler(stream)
    file_handler = RotatingFileHandler(
        settings.log_dir / "repopilot.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logging.getLogger("repopilot").addHandler(file_handler)
    logging.getLogger("repopilot").setLevel(logging.INFO)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(f"repopilot.{name}")
