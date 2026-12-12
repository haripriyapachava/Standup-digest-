"""Configure redacted application logging to the local execution log."""

import logging
import re
import time
from collections import deque
from pathlib import Path
from typing import Any

DEFAULT_LOG_PATH = (
    Path(__file__).resolve().parents[1] / "logs" / "execution.log"
)
APP_LOGGER_NAME = "standup_digest"

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|client[_-]?secret|private[_-]?key|credentials?|"
    r"password|passwd|secret|access[_-]?token|refresh[_-]?token|token|"
    r"authorization)(\s*[:=]\s*)"
    r'("[^"]*"|\'[^\']*\'|[^\s,;]+)'
)
_BEARER_SECRET = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_LOG_ENTRY = re.compile(
    r"^(?P<timestamp>\S+)\s+"
    r"(?P<level>DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+"
    r"(?P<logger>\S+)\s+(?P<message>.*)$"
)


def _redact_secrets(message: str) -> str:
    message = _BEARER_SECRET.sub("Bearer [REDACTED]", message)
    return _SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", message)


class _RedactingFormatter(logging.Formatter):
    converter = time.gmtime

    def format(self, record: logging.LogRecord) -> str:
        return _redact_secrets(super().format(record))


def configure_logging(
    log_path: str | Path = DEFAULT_LOG_PATH,
) -> logging.Logger:
    """Configure one file handler for the application logger and return it."""
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    resolved_path = str(path.resolve())

    app_logger = logging.getLogger(APP_LOGGER_NAME)
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False

    for handler in app_logger.handlers:
        if getattr(handler, "_standup_log_path", None) == resolved_path:
            return app_logger

    file_handler = logging.FileHandler(path, encoding="utf-8")
    setattr(file_handler, "_standup_log_path", resolved_path)
    file_handler.setFormatter(
        _RedactingFormatter(
            "%(asctime)sZ %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    app_logger.addHandler(file_handler)
    return app_logger


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced application logger with file logging configured."""
    configure_logging()
    return logging.getLogger(f"{APP_LOGGER_NAME}.{name}")


def get_recent_log_entries(
    limit: int = 100,
    log_path: str | Path = DEFAULT_LOG_PATH,
) -> list[dict[str, Any]]:
    """Read recent structured log lines without exposing multiline tracebacks."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200.")

    with Path(log_path).open(encoding="utf-8") as log_file:
        recent_lines = deque(log_file, maxlen=limit)

    entries: list[dict[str, Any]] = []
    for line in reversed(recent_lines):
        match = _LOG_ENTRY.match(line.rstrip("\r\n"))
        if match is None:
            continue
        entries.append(
            {
                "timestamp": match.group("timestamp"),
                "level": match.group("level"),
                "logger": match.group("logger"),
                "message": _redact_secrets(match.group("message")),
            }
        )
    return entries
