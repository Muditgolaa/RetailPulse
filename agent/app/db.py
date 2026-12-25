"""Database access for the tools."""
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings


async def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Runs one query and returns the rows as dicts. Values are always passed as params, never pasted into the SQL."""
    async with await psycopg.AsyncConnection.connect(get_settings().database_url, row_factory=dict_row) as conn:
        cursor = await conn.execute(sql, params)
        return await cursor.fetchall()



async def execute_all(statements: list[tuple[str, tuple[Any, ...]]]) -> None:
    """Runs several writes in one transaction: they all succeed, or none of them do."""
    async with await psycopg.AsyncConnection.connect(get_settings().database_url) as conn:
        async with conn.transaction():
            for sql, params in statements:
                await conn.execute(sql, params)