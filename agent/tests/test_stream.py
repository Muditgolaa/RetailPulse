"""Streaming: /chat/stream sends Server-Sent Events while the agent works."""
import json

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import P302_DEL01, call_tool, reply

client = TestClient(app)


def events(res) -> list[dict]:
    """Each SSE event is a line starting with 'data: ' followed by JSON."""
    return [json.loads(line[len("data: "):]) for line in res.text.splitlines() if line.startswith("data: ")]


def test_streams_tool_events_then_text_then_done(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(call_tool("check_stock", {"product": "P302"}), reply("DEL01 has 3 units left."))

    res = client.post("/chat/stream", json={"message": "P302 stock?", "thread_id": "t-stream"})

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    got = events(res)
    assert got[0] == {"type": "tool", "name": "check_stock"}
    tokens = [e["text"] for e in got if e["type"] == "token"]
    assert len(tokens) > 1  # arrived in pieces, not as one block
    assert "".join(tokens) == "DEL01 has 3 units left."
    assert got[-1] == {"type": "done", "thread_id": "t-stream", "pending_approval": None, "warnings": []}


def test_stream_reports_a_paused_reorder_in_the_done_event(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(call_tool("propose_reorder", {"sku": "P302", "store_code": "DEL01"}))

    got = events(client.post("/chat/stream", json={"message": "Reorder P302 at DEL01", "thread_id": "t-stream-pause"}))

    assert got[-1]["type"] == "done"
    assert got[-1]["pending_approval"]["quantity"] == 16
