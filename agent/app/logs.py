"""Logs as one JSON object per line, so a log viewer (Render's Logs tab, Datadog, ...) can search and filter them.
Every line carries the request id, so all lines of one request can be found together.
We never log message text or keys: only what happened, how long it took and which tools ran."""
import json
import logging
from contextvars import ContextVar

# The current request's id. A ContextVar keeps a separate value for each request, even when many run at once.
request_id: ContextVar[str] = ContextVar("request_id", default="-")

EXTRA_FIELDS = ("method", "path", "status", "duration_ms", "thread_id", "tools_used", "warnings", "error")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "message": record.getMessage(),
            "request_id": request_id.get(),
        }
        # Values passed with log.info("...", extra={...}) become attributes of the record.
        entry.update({field: getattr(record, field) for field in EXTRA_FIELDS if hasattr(record, field)})
        return json.dumps(entry)


def setup_logging(level: str = "INFO") -> logging.Logger:
    handler = logging.StreamHandler()  # stderr, which Render and Docker collect
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("agent")
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False  # don't print each line a second time through the root logger
    return logger
