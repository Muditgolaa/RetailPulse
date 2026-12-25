"""Tools the agent may call. The model only picks a tool and its arguments; this code runs it.
search_policy and check_stock only read. propose_reorder pauses for a manager and writes only after approval."""
from typing import Annotated

from langchain_core.tools import tool
from langgraph.types import interrupt
from psycopg.types.json import Jsonb
from pydantic import Field

from app.config import get_settings
from app.db import execute_all, fetch_all
from app.embeddings import embed, to_pgvector
from app.stock import StockLevel, assess

Sku = Annotated[str, Field(pattern=r"^[A-Za-z]\d{3,5}$", description="Product SKU, e.g. P302")]
StoreCode = Annotated[str, Field(pattern=r"^[A-Za-z]{3,5}\d{2}$", description="Store code: DEL01, GGN01, NOIDA01 or FAR01")]

# Stock rows with units sold in the last 14 full days, the same window as the Node.js dashboard.
STOCK_SQL = """
    SELECT p.sku, p.name, s.code AS store, i."onHand", i.reserved, i."incomingQty", i."reorderPoint",
           i."safetyStock", i."leadTimeDays", i.version,
           COALESCE((SELECT SUM(qty) FROM sales_daily sd
                     WHERE sd."storeId" = i."storeId" AND sd."productId" = i."productId"
                       AND sd."saleDate" >= CURRENT_DATE - 14 AND sd."saleDate" < CURRENT_DATE), 0)::int AS sold
    FROM inventory i
    JOIN products p ON p.id = i."productId"
    JOIN stores s ON s.id = i."storeId"
    WHERE p.active
"""


def _assess(row: dict) -> dict:
    level = StockLevel(
        on_hand=row["onHand"], reserved=row["reserved"], incoming=row["incomingQty"], reorder_point=row["reorderPoint"],
        safety_stock=row["safetyStock"], lead_time_days=row["leadTimeDays"], sold_last_14_days=row["sold"],
    )
    return {"sku": row["sku"], "name": row["name"], "store": row["store"], **assess(level)}


@tool
async def search_policy(question: Annotated[str, Field(min_length=3, max_length=300)]) -> list[dict] | dict:
    """Search NovaMart's approved policy documents (returns, warranty, delivery, payments, membership).
    Use it for any question about rules or benefits."""
    settings = get_settings()
    vector = to_pgvector(await embed(question))
    rows = await fetch_all(
        """
        SELECT "documentTitle", section, version, tier, content, 1 - (embedding <=> %s::vector) AS similarity
        FROM knowledge_chunks
        WHERE embedding IS NOT NULL AND region = 'IN' AND "effectiveDate" <= CURRENT_DATE
        ORDER BY embedding <=> %s::vector
        LIMIT %s
        """,
        (vector, vector, settings.rag_top_k),
    )
    found = [r for r in rows if r["similarity"] >= settings.rag_min_similarity]
    if not found:
        return {"error": "No approved policy covers this. Say so and suggest contacting support."}
    return [
        {
            "source": f'{r["documentTitle"]} › {r["section"]} (v{r["version"]})',
            "applies_to_tier": r["tier"],
            "text": r["content"].split("\n\n", 1)[-1],  # drop the "Title › Section" line added for search
        }
        for r in found
    ]


ProductQuery = Annotated[str, Field(min_length=2, max_length=80, description="SKU like P302, or part of the product name")]


async def find_stock(product: str, store_code: str | None = None) -> list[dict] | dict:
    """Shared by the agent's check_stock tool and the MCP server, so both answer the same way."""
    # Match the SKU exactly, or every word of the name in any order:
    # "samsung refrigerator" finds "Samsung 253 L Double Door Refrigerator".
    words = product.split()[:5]
    sql = STOCK_SQL + " AND (p.sku = upper(%s) OR (" + " AND ".join(["p.name ILIKE %s"] * len(words)) + "))"
    params: tuple = (product, *[f"%{w}%" for w in words])
    if store_code:
        sql += " AND s.code = upper(%s)"
        params += (store_code,)
    rows = await fetch_all(sql + " ORDER BY p.sku, s.code LIMIT 12", params)
    if not rows:
        return {"error": f"No product matching '{product}'" + (f" at {store_code.upper()}" if store_code else "")}
    return [_assess(r) for r in rows]


@tool
async def check_stock(product: ProductQuery, store_code: StoreCode | None = None) -> list[dict] | dict:
    """Check live stock for a product at one store, or at every store when store_code is left out.
    Returns available units, incoming units, days of cover and a severity of OK, LOW or CRITICAL."""
    return await find_stock(product, store_code)


@tool
async def propose_reorder(sku: Sku, store_code: StoreCode) -> dict:
    """Propose a supplier reorder for one product at one store. The quantity is calculated, not chosen by you.
    A manager must approve it before anything is ordered; this tool waits for that decision."""
    rows = await fetch_all(STOCK_SQL + " AND p.sku = upper(%s) AND s.code = upper(%s)", (sku, store_code))
    if not rows:
        return {"error": f"No stock record for {sku.upper()} at {store_code.upper()}"}
    stock = _assess(rows[0])
    if stock["suggested_qty"] == 0:
        reason = (
            "Stock is above the reorder point, so no reorder is needed."
            if stock["severity"] == "OK"
            else "Stock is at or below the reorder point, but the calculated quantity is 0 because recent sales are too low."
        )
        return {"proposal": None, "reason": reason, "stock": stock}

    proposal = {"sku": stock["sku"], "name": stock["name"], "store": stock["store"], "quantity": stock["suggested_qty"]}

    # Pause the whole graph here. The checkpointer saves it; POST /approve resumes it with the manager's decision.
    # On resume this tool runs again from the top, so everything above must be safe to repeat (it only reads).
    decision = interrupt({"type": "reorder", **proposal, "severity": stock["severity"]})

    if not decision.get("approved"):
        return {"status": "REJECTED", "proposal": proposal, "note": decision.get("note")}
    # The stock was read again on resume. If the quantity changed, the manager approved different numbers.
    if decision.get("quantity") != proposal["quantity"]:
        return {"status": "STALE", "proposal": proposal, "note": "Stock changed while waiting. Ask again for a fresh proposal."}

    await place_reorder(proposal, rows[0]["version"], decision.get("note"))
    return {"status": "APPROVED", "proposal": proposal, "note": "Ordered: the units now show as incoming stock."}


async def place_reorder(proposal: dict, version: int, note: str | None) -> None:
    """Approval places the supplier order, like the Node.js dashboard: the units become incoming stock, and it's audited.
    Every stock change raises the row's version, so "AND i.version" lets the write through only if nothing changed since
    we read it. Two approvals at the same moment read the same version: the first one wins, the second gets WriteConflict."""
    await execute_all([
        (
            """UPDATE inventory i SET "incomingQty" = "incomingQty" + %s, version = version + 1, "updatedAt" = now()
               FROM products p, stores s
               WHERE p.id = i."productId" AND s.id = i."storeId" AND p.sku = %s AND s.code = %s
                 AND i.version = %s""",
            (proposal["quantity"], proposal["sku"], proposal["store"], version),
        ),
        (
            """INSERT INTO audit_logs ("actorEmail", action, entity, "entityId", details)
               VALUES ('python-agent', 'REPLENISHMENT_APPROVED', 'inventory', %s, %s)""",
            (f'{proposal["sku"]}@{proposal["store"]}', Jsonb({**proposal, "note": note, "approvedVia": "agent"})),
        ),
    ])


TOOLS = [search_policy, check_stock, propose_reorder]