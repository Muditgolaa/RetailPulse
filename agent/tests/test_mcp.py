"""The MCP server, tested with a real MCP client connected in memory (no subprocess needed)."""
import asyncio

from mcp.client.client import Client

from app.mcp_server import mcp
from tests.conftest import P302_DEL01


async def with_client(action):
    async with Client(mcp) as client:
        return await action(client)


def test_lists_only_the_read_only_stock_tool():
    tools = asyncio.run(with_client(lambda c: c.list_tools()))
    assert [t.name for t in tools.tools] == ["check_stock"]  # no reorder tool: that needs a manager


def test_check_stock_returns_live_stock(fake_db):
    fake_db.rows = [P302_DEL01]
    result = asyncio.run(with_client(lambda c: c.call_tool("check_stock", {"product": "P302", "store_code": "DEL01"})))
    assert not result.is_error
    # MCP returns the data twice: as text for the model, and as structured JSON for programs
    [stock] = result.structured_content["result"]
    assert stock["store"] == "DEL01"
    assert stock["severity"] == "CRITICAL"


def test_rejects_a_bad_store_code_before_touching_the_database(fake_db):
    result = asyncio.run(with_client(lambda c: c.call_tool("check_stock", {"product": "P302", "store_code": "MUMBAI!"})))
    assert result.is_error
    assert fake_db.queries == []