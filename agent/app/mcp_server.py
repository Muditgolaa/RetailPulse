"""MCP server: lets any MCP client (Claude Desktop, MCP Inspector, an IDE) check NovaMart stock.

It's read-only on purpose: reordering needs a manager's approval, which only the agent API has.

Run:  .venv/bin/python -m app.mcp_server     (talks MCP over stdin/stdout)
"""
from mcp.server.mcpserver import MCPServer

from app.tools import ProductQuery, StoreCode, find_stock

mcp = MCPServer(
    name="RetailPulse Stock",
    instructions="Live stock levels for NovaMart's four Delhi NCR stores: DEL01, GGN01, NOIDA01 and FAR01.",
)


@mcp.tool()
async def check_stock(product: ProductQuery, store_code: StoreCode | None = None) -> list[dict] | dict:
    """Check live stock for a product (SKU like P302, or words from its name) at one store, or at every store.
    Returns available units, incoming units, days of cover and a severity of OK, LOW or CRITICAL."""
    return await find_stock(product, store_code)


if __name__ == "__main__":
    # stdio transport: the client starts this process and talks to it through stdin/stdout,
    # so nothing in this server may print() to stdout. Use logging (it goes to stderr) instead.
    mcp.run()