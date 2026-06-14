import aiomysql
from app.config import settings

_pool: aiomysql.Pool | None = None


async def get_pool() -> aiomysql.Pool:
    global _pool
    if _pool is None:
        _pool = await aiomysql.create_pool(
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
            db=settings.DB_NAME,
            charset="utf8mb4",
            autocommit=True,
            minsize=2,
            maxsize=10,
        )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        await _pool.wait_closed()
        _pool = None


async def explain_query(sql: str) -> tuple[bool, str]:
    """Validate SQL with EXPLAIN — catches syntax errors and missing tables/columns."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            try:
                await cur.execute(f"EXPLAIN {sql}")
                return True, ""
            except Exception as exc:
                return False, str(exc)


async def execute_select(sql: str, max_rows: int = 500) -> list[dict]:
    """Execute a SELECT query and return rows as dicts, capped at max_rows."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(sql)
            rows = await cur.fetchmany(max_rows)
            return [dict(row) for row in rows]
