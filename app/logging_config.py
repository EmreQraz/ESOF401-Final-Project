"""Structured JSON logging.

Every log line is written to standard output as one JSON object, for example:

    {"timestamp": "...", "level": "WARNING", "logger": "app.routes",
     "message": "Task not found", "task_id": 7}

Docker collects standard output automatically, and log tools such as Loki can
filter on JSON fields (for example level="ERROR") without fragile text parsing.
"""

import json
import logging
import sys
from datetime import UTC, datetime

# Attributes that every LogRecord has. Anything else on a record was added by
# the caller through `extra={...}` and is copied into the JSON output.
# "color_message" is an extra that uvicorn adds for coloured console output.
_STANDARD_RECORD_ATTRIBUTES = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
    "message",
    "asctime",
    "color_message",
}

# The handler this module installed, so repeated calls do not add duplicates.
_json_handler: logging.Handler | None = None


class JsonFormatter(logging.Formatter):
    """Format a log record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_ATTRIBUTES:
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        # default=str turns values JSON does not know (e.g. datetime) into text.
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(level: str) -> None:
    """Send all application and uvicorn logs to stdout as JSON."""
    global _json_handler
    root_logger = logging.getLogger()
    if _json_handler is None:
        _json_handler = logging.StreamHandler(sys.stdout)
        _json_handler.setFormatter(JsonFormatter())
        root_logger.addHandler(_json_handler)
    root_logger.setLevel(level)

    # Uvicorn installs its own plain-text handlers and its own log level.
    # Removing the handlers and letting the records propagate to the root
    # logger makes uvicorn's messages JSON too; resetting the level to NOTSET
    # makes uvicorn follow LOG_LEVEL like the rest of the application.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
        uvicorn_logger.setLevel(logging.NOTSET)

    # Uvicorn's plain-text access log is replaced by our own JSON request log
    # (see app/main.py), so it is switched off to avoid duplicate lines.
    logging.getLogger("uvicorn.access").disabled = True
