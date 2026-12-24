"""Structured JSON logging with request_id and run_id.

Owner: API Developer + Tool Developer

Usage (API Developer, once at startup):
    from app.monitoring.logging_config import configure_logging
    configure_logging()

Per request (middleware):   set_log_context(request_id=new_request_id())
When a workflow starts:     set_log_context(run_id=run_id)
After the request:          clear_log_context()

Every log line is one JSON object. Secrets are redacted and only the
exception TYPE is logged (never the message or the stack trace).
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Dict, Optional

_request_id: ContextVar[Optional[str]] = ContextVar("request_id", default=None)
_run_id: ContextVar[Optional[str]] = ContextVar("run_id", default=None)

_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
_SECRET_VALUE = re.compile(
    r"(?i)(api[_-]?key|token|password|passwd|secret|authorization)\s*[=:]\s*\S+"
)
_SENSITIVE_KEY = re.compile(r"(?i)(api[_-]?key|token|password|passwd|secret|authorization)")

_STANDARD_ATTRS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}
_HANDLER_MARK = "_engine_json_handler"


def new_request_id() -> str:
    """Create a short unique request ID."""
    return f"REQ-{uuid.uuid4().hex[:12].upper()}"


def set_log_context(request_id: Optional[str] = None, run_id: Optional[str] = None) -> None:
    """Attach request_id and/or run_id to every log line in this context."""
    if request_id is not None:
        _request_id.set(str(request_id)[:64])
    if run_id is not None:
        _run_id.set(str(run_id)[:64])


def clear_log_context() -> None:
    _request_id.set(None)
    _run_id.set(None)


def get_log_context() -> Dict[str, Optional[str]]:
    return {"request_id": _request_id.get(), "run_id": _run_id.get()}


def _redact(text: str) -> str:
    text = _BEARER.sub("Bearer [REDACTED]", text)
    return _SECRET_VALUE.sub(lambda m: f"{m.group(1)}=[REDACTED]", text)


def _clean(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _redact(str(value))


class JsonFormatter(logging.Formatter):
    """Format each log record as a single JSON line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact(record.getMessage()),
            "request_id": _request_id.get(),
            "run_id": _run_id.get(),
        }

        # Extra fields passed with logger.info(..., extra={...}), e.g. tool, status.
        for key, value in record.__dict__.items():
            if key in _STANDARD_ATTRS or key.startswith("_") or key in payload:
                continue
            payload[key] = "[REDACTED]" if _SENSITIVE_KEY.search(key) else _clean(value)

        if record.exc_info and record.exc_info[0] is not None:
            payload.setdefault("error_type", record.exc_info[0].__name__)

        return json.dumps(payload, default=str)


def configure_logging(level: Optional[str] = None) -> None:
    """Send all logs to stdout as JSON. Safe to call more than once."""
    level_name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()

    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    setattr(handler, _HANDLER_MARK, True)

    root.addHandler(handler)
    root.setLevel(getattr(logging, level_name, logging.INFO))