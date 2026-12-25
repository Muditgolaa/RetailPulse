"""Where conversations are saved. "memory" keeps them in this process (tests, quick runs);
"postgres" saves them in the database, so they survive restarts and redeploys."""
from contextlib import asynccontextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

# LangGraph's tables live in their own schema. Prisma (the Node.js app) only manages "public",
# so it never sees them and `prisma migrate dev` never reports drift or offers to reset the database.
SCHEMA = "agent"


@asynccontextmanager
async def open_checkpointer(store: str, database_url: str):
    """Opens the checkpointer at startup and closes it at shutdown (used by FastAPI's lifespan)."""
    if store == "memory":
        yield InMemorySaver()
        return

    pool = AsyncConnectionPool(
        database_url,
        min_size=1,
        max_size=5,
        open=False,
        # What AsyncPostgresSaver needs: autocommit, dict rows, no prepared statements (safe behind poolers).
        kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None,
                "options": f"-c search_path={SCHEMA}"},
    )
    await pool.open()
    try:
        async with pool.connection() as conn:
            await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        saver: BaseCheckpointSaver = AsyncPostgresSaver(pool)
        await saver.setup()  # creates or upgrades its tables; safe to run on every start
        yield saver
    finally:
        await pool.close()
