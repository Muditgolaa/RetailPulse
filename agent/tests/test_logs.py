"""Structured logs: one JSON line per request, tied together by a request id, with no message text."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.logs import JsonFormatter
from app.main import app
from tests.conftest import reply

client = TestClient(app)


@pytest.fixture
def log_lines():
    """Collects what the 'agent' logger writes, formatted exactly as in production."""
    lines: list[dict] = []

    class Collect(logging.Handler):
        def emit(self, record):
            lines.append(json.loads(JsonFormatter().format(record)))

    handler = Collect()
    logging.getLogger("agent").addHandler(handler)
    yield lines
    logging.getLogger("agent").removeHandler(handler)


def test_every_response_has_a_request_id():
    res = client.get("/health")
    assert len(res.headers["X-Request-ID"]) == 12


def test_a_safe_caller_request_id_is_kept_and_an_unsafe_one_replaced():
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    assert client.get("/health", headers={"X-Request-ID": "bad id\nfake log line"}).headers["X-Request-ID"] != "bad id\nfake log line"


def test_a_chat_logs_json_lines_with_the_same_request_id_and_no_message_text(use_model, log_lines):
    use_model(reply("Hello!"))
    client.post("/chat", json={"message": "my secret question", "thread_id": "t-logs"}, headers={"X-Request-ID": "req-1"})

    answered, request = log_lines[-2], log_lines[-1]
    assert answered["message"] == "agent answered"
    assert answered["thread_id"] == "t-logs"
    assert request == {**request, "message": "request", "path": "/chat", "status": 200, "request_id": "req-1"}
    assert {line["request_id"] for line in log_lines[-2:]} == {"req-1"}
    assert "my secret question" not in json.dumps(log_lines)  # questions can contain personal data


def test_health_checks_are_not_logged(log_lines):
    client.get("/health")
    assert log_lines == []
