"""API tests. The real Groq model is replaced by fakes, so tests are free, fast and always give the same result."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.llm import get_chat_model
from app.main import app
from tests.conftest import FakeModel, reply

client = TestClient(app)


class BrokenModel(FakeModel):
    """A model that always fails, like Groq timing out."""

    async def ainvoke(self, *args, **kwargs):
        raise TimeoutError("Groq did not answer")


def test_health_needs_no_ai_or_database():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_chat_returns_the_model_reply_and_a_new_thread_id(use_model):
    use_model(reply("Hello from NovaMart!"))
    res = client.post("/chat", json={"message": "hi"})
    assert res.status_code == 200
    body = res.json()
    assert body["reply"] == "Hello from NovaMart!"
    assert body["tools_used"] == []
    assert len(body["thread_id"]) == 32


def test_chat_keeps_the_thread_id_it_was_given(use_model):
    use_model(reply("ok"))
    res = client.post("/chat", json={"message": "hi", "thread_id": "demo-1"})
    assert res.json()["thread_id"] == "demo-1"


@pytest.mark.parametrize(
    "body",
    [
        {},  # no message
        {"message": ""},  # empty
        {"message": "x" * 1001},  # too long
        {"message": "hi", "thread_id": "has spaces!"},  # unsafe thread id
    ],
)
def test_chat_rejects_invalid_requests_with_422(use_model, body):
    use_model(reply("unused"))
    assert client.post("/chat", json=body).status_code == 422


def test_chat_returns_503_when_the_model_fails():
    app.dependency_overrides[get_chat_model] = lambda: BrokenModel(messages=iter([]))
    res = client.post("/chat", json={"message": "hi"})
    app.dependency_overrides.clear()
    assert res.status_code == 503
    assert "unavailable" in res.json()["detail"]


def test_chat_returns_503_without_an_api_key():
    app.dependency_overrides[get_settings] = lambda: Settings(groq_api_key=None)
    res = client.post("/chat", json={"message": "hi"})
    app.dependency_overrides.clear()
    assert res.status_code == 503
    assert "GROQ_API_KEY" in res.json()["detail"]