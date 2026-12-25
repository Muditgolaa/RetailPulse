"""The agent graph: tool calls, memory per thread_id, bad tool arguments and runaway loops.
Reorder approval is in test_approval.py."""
import asyncio

from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

from app.main import app, checkpointer
from app.tools import check_stock, propose_reorder, search_policy
from tests.conftest import P302_DEL01, call_tool, reply

client = TestClient(app)


def saved_messages(thread_id: str) -> list:
    return checkpointer.get({"configurable": {"thread_id": thread_id}})["channel_values"]["messages"]


def test_runs_a_tool_and_answers_from_its_result(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(call_tool("check_stock", {"product": "P302", "store_code": "DEL01"}), reply("DEL01 has 3 left: CRITICAL."))

    res = client.post("/chat", json={"message": "How is P302 at DEL01?", "thread_id": "t-stock"})

    assert res.status_code == 200
    assert res.json()["tools_used"] == ["check_stock"]
    tool_result = next(m for m in saved_messages("t-stock") if isinstance(m, ToolMessage))
    assert '"severity": "CRITICAL"' in tool_result.content  # calculated by our code, not the model
    assert fake_db.queries[0][1] == ("P302", "%P302%", "DEL01")  # values passed as params, never pasted into SQL


def test_check_stock_matches_every_word_of_the_name(fake_db):
    fake_db.rows = [P302_DEL01]
    asyncio.run(check_stock.ainvoke({"product": "Samsung refrigerator"}))
    sql, params = fake_db.queries[0]
    assert params == ("Samsung refrigerator", "%Samsung%", "%refrigerator%")
    assert sql.count("p.name ILIKE %s") == 2


def test_remembers_the_conversation_by_thread_id(use_model):
    use_model(reply("Hi Mudit!"), reply("You said your name is Mudit."))
    client.post("/chat", json={"message": "I'm Mudit", "thread_id": "t-memory"})
    client.post("/chat", json={"message": "What's my name?", "thread_id": "t-memory"})

    assert len(saved_messages("t-memory")) == 4  # question, answer, question, answer


def test_a_new_thread_starts_empty(use_model):
    use_model(reply("Hello!"))
    client.post("/chat", json={"message": "hi", "thread_id": "t-fresh"})
    assert len(saved_messages("t-fresh")) == 2


def test_bad_tool_arguments_go_back_to_the_model_as_an_error(use_model, fake_db):
    use_model(call_tool("check_stock", {"product": "P302", "store_code": "MUMBAI!"}), reply("Which store do you mean?"))

    res = client.post("/chat", json={"message": "stock in Mumbai", "thread_id": "t-bad-args"})

    assert res.status_code == 200
    error = next(m for m in saved_messages("t-bad-args") if isinstance(m, ToolMessage))
    assert error.status == "error"
    assert fake_db.queries == []  # invalid arguments never reach the database


def test_stops_an_agent_that_never_finishes(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(*[call_tool("check_stock", {"product": "P302"}, f"call_{i}") for i in range(20)])

    res = client.post("/chat", json={"message": "loop forever"})

    assert res.status_code == 503
    assert "couldn't finish" in res.json()["detail"]


def test_policy_search_says_not_found_below_the_similarity_threshold(fake_db):
    fake_db.rows = [{"documentTitle": "Payments", "section": "Cash", "version": "1", "tier": "ALL", "content": "x", "similarity": 0.37}]
    result = asyncio.run(search_policy.ainvoke({"question": "Can I pay with Bitcoin?"}))
    assert "No approved policy" in result["error"]


def test_no_proposal_explains_why_when_nothing_is_selling(fake_db):
    fake_db.rows = [{**P302_DEL01, "sold": 0}]  # low stock, but no sales in 14 days
    result = asyncio.run(propose_reorder.ainvoke({"sku": "P302", "store_code": "DEL01"}))
    assert result["proposal"] is None
    assert "recent sales are too low" in result["reason"]