"""Shared test helpers. pytest loads this file automatically before the tests."""
import json
import re

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk

import app.tools
from app.llm import get_chat_model
from app.main import app as api


class FakeModel(GenericFakeChatModel):
    """Replies with the messages it was given, in order. Accepts tools like a real model would."""

    def bind_tools(self, tools, **kwargs):
        return self

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        """Streaming, like a real model: a tool call arrives in one piece, text arrives word by word.
        (The built-in fake drops tool calls when streaming, so we replace its version.)"""
        message = next(self.messages)
        if message.tool_calls:
            calls = [{"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
                     for i, c in enumerate(message.tool_calls)]
            pieces = [AIMessageChunk(content="", tool_call_chunks=calls)]
        else:
            pieces = [AIMessageChunk(content=word) for word in re.split(r"(\s)", message.content) if word]
        for piece in pieces:
            chunk = ChatGenerationChunk(message=piece)
            if run_manager:
                run_manager.on_llm_new_token(piece.content, chunk=chunk)  # this is what LangGraph streams
            yield chunk


def reply(text: str) -> AIMessage:
    return AIMessage(text)


def call_tool(name: str, args: dict, call_id: str = "call_1") -> AIMessage:
    """A model message asking our code to run a tool, like Groq returns."""
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


# One stock row as the database would return it: P302 at DEL01, selling 1 a day with 3 left.
P302_DEL01 = {
    "sku": "P302", "name": "Samsung 253 L Double Door Refrigerator", "store": "DEL01",
    "onHand": 3, "reserved": 0, "incomingQty": 0, "reorderPoint": 6, "safetyStock": 2, "leadTimeDays": 10, "sold": 14, "version": 7,
}


@pytest.fixture
def use_model():
    """Use: use_model(reply("hi"), call_tool(...)) to script what the 'LLM' says."""

    def _use(*messages: AIMessage) -> None:
        script = iter(messages)  # one script shared by every request in the test, so replies continue in order
        api.dependency_overrides[get_chat_model] = lambda: FakeModel(messages=script)

    yield _use
    api.dependency_overrides.clear()


@pytest.fixture
def fake_db(monkeypatch):
    """Replaces the database and the embedding model, so tests run without Docker or downloads.
    Set fake_db.rows to what the next query should return; fake_db.queries and fake_db.writes record what was asked."""

    class FakeDb:
        rows: list[dict] = []
        queries: list[tuple] = []
        writes: list[list[tuple]] = []  # one entry per transaction

        async def fetch_all(self, sql, params=()):
            self.queries.append((sql, params))
            return self.rows

        async def execute_all(self, statements):
            self.writes.append(statements)

    db = FakeDb()
    db.queries, db.writes = [], []
    monkeypatch.setattr(app.tools, "fetch_all", db.fetch_all)
    monkeypatch.setattr(app.tools, "execute_all", db.execute_all)

    async def fake_embed(text):
        return [0.0] * 384

    monkeypatch.setattr(app.tools, "embed", fake_embed)
    return db


@pytest.fixture
def manager_key(monkeypatch):
    """Turns approvals on with a known key for the test, and returns the headers a manager would send."""
    from app.config import Settings, get_settings

    api.dependency_overrides[get_settings] = lambda: Settings(manager_api_key="test-manager-key")
    yield {"X-Manager-Key": "test-manager-key"}
    api.dependency_overrides.pop(get_settings, None)