"""Human in the loop: propose_reorder pauses the graph until a manager approves or rejects it."""
import asyncio

import httpx
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

import app.tools
from app.config import Settings, get_settings
from app.db import WriteConflict
from app.main import app as api, checkpointer
from tests.conftest import P302_DEL01, call_tool, reply

client = TestClient(api)

PROPOSE = call_tool("propose_reorder", {"sku": "P302", "store_code": "DEL01"})


def tool_results(thread_id: str) -> list[ToolMessage]:
    messages = checkpointer.get({"configurable": {"thread_id": thread_id}})["channel_values"]["messages"]
    return [m for m in messages if isinstance(m, ToolMessage)]


def propose(thread_id: str):
    return client.post("/chat", json={"message": "Reorder P302 at DEL01", "thread_id": thread_id})


def test_a_proposal_pauses_and_waits_for_a_manager(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE)

    res = propose("t-pause")

    assert res.status_code == 200
    body = res.json()
    # 1 a day for (10 + 7) days + 2 safety − 3 available = 16, from the calculator, not the model
    assert body["pending_approval"]["quantity"] == 16
    assert "waiting for a manager" in body["reply"]
    assert fake_db.writes == []  # nothing is ordered yet


def test_approving_places_the_order_and_the_agent_continues(use_model, fake_db, manager_key):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE, reply("Approved: 16 units are on their way to DEL01."))
    propose("t-approve")

    res = client.post("/approve", json={"thread_id": "t-approve", "approved": True}, headers=manager_key)

    assert res.status_code == 200
    assert res.json()["pending_approval"] is None
    assert res.json()["tools_used"] == ["propose_reorder"]
    assert '"status": "APPROVED"' in tool_results("t-approve")[-1].content
    [transaction] = fake_db.writes  # one transaction: the stock update and the audit row together
    assert transaction[0][1] == (16, "P302", "DEL01", 7)  # 7: only if the stock row is still the version we read
    assert "audit_logs" in transaction[1][0]


def test_rejecting_orders_nothing(use_model, fake_db, manager_key):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE, reply("OK, the reorder was rejected."))
    propose("t-reject")

    res = client.post("/approve", json={"thread_id": "t-reject", "approved": False, "note": "Supplier strike"}, headers=manager_key)

    assert res.status_code == 200
    assert '"status": "REJECTED"' in tool_results("t-reject")[-1].content
    assert fake_db.writes == []


def test_a_proposal_can_only_be_decided_once(use_model, fake_db, manager_key):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE, reply("Approved."))
    propose("t-twice")
    client.post("/approve", json={"thread_id": "t-twice", "approved": True}, headers=manager_key)

    again = client.post("/approve", json={"thread_id": "t-twice", "approved": True}, headers=manager_key)

    assert again.status_code == 409
    assert len(fake_db.writes) == 1  # ordered once, not twice


def test_two_approvals_at_the_same_moment_order_once(use_model, fake_db, manager_key, monkeypatch):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE, reply("Approved."), reply("Approved."))
    propose("t-race")
    both_have_read = asyncio.Barrier(2)
    used_versions = set()

    async def write_like_postgres(statements):
        """Holds both requests until each has read the stock, then lets a version be used only once."""
        await both_have_read.wait()
        version = statements[0][1][-1]
        if version in used_versions:
            raise WriteConflict
        used_versions.add(version)
        fake_db.writes.append(statements)

    monkeypatch.setattr(app.tools, "execute_all", write_like_postgres)

    async def approve_twice():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://test") as http:
            body = {"thread_id": "t-race", "approved": True}
            return await asyncio.gather(*[http.post("/approve", json=body, headers=manager_key) for _ in range(2)])

    responses = asyncio.run(approve_twice())

    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(fake_db.writes) == 1  # ordered once, not twice


def test_new_messages_wait_until_the_proposal_is_decided(use_model, fake_db):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE)
    propose("t-busy")

    res = client.post("/chat", json={"message": "hello?", "thread_id": "t-busy"})

    assert res.status_code == 409


def test_stock_that_changed_while_waiting_is_not_ordered(use_model, fake_db, manager_key):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE, reply("Stock changed, please ask again."))
    propose("t-stale")
    fake_db.rows = [{**P302_DEL01, "onHand": 1}]  # 2 more sold before the manager answered: now 18 are needed

    client.post("/approve", json={"thread_id": "t-stale", "approved": True}, headers=manager_key)

    assert '"status": "STALE"' in tool_results("t-stale")[-1].content
    assert fake_db.writes == []


def test_approving_needs_the_manager_key(use_model, fake_db, manager_key):
    fake_db.rows = [P302_DEL01]
    use_model(PROPOSE)
    propose("t-auth")

    missing = client.post("/approve", json={"thread_id": "t-auth", "approved": True})
    wrong = client.post("/approve", json={"thread_id": "t-auth", "approved": True}, headers={"X-Manager-Key": "guess"})

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert fake_db.writes == []


def test_approvals_are_off_without_a_configured_key():
    # Set the settings in the test itself, so a MANAGER_API_KEY in your .env can't change the result.
    api.dependency_overrides[get_settings] = lambda: Settings(manager_api_key=None)
    res = client.post("/approve", json={"thread_id": "t-off", "approved": True}, headers={"X-Manager-Key": "anything"})
    api.dependency_overrides.pop(get_settings, None)
    assert res.status_code == 503