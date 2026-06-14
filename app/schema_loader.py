"""
Loads the live database schema from INFORMATION_SCHEMA.
Only DDL structure is used — no row data ever leaves the database.

Three cached artifacts:
  _summary_cache  : compact table→columns list (for Table Router node)
  _table_ddl_cache: per-table CREATE TABLE DDL (for Schema Fetcher node)
"""
from collections import defaultdict

import aiomysql

from app.config import settings

_summary_cache: str | None = None
_table_ddl_cache: dict[str, str] = {}


async def _connect_info_schema() -> aiomysql.Connection:
    return await aiomysql.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        db="information_schema",
        charset="utf8mb4",
    )


async def get_all_table_names() -> list[str]:
    conn = await _connect_info_schema()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT TABLE_NAME FROM TABLES "
                "WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE' "
                "ORDER BY TABLE_NAME",
                (settings.DB_NAME,),
            )
            return [row["TABLE_NAME"] for row in await cur.fetchall()]
    finally:
        conn.close()


async def get_schema_summary() -> str:
    """
    Compact one-line-per-table summary used by the Table Router node.
    Example line:  - ach: id, coding_date, facility_code, encounter_count, ...
    """
    global _summary_cache
    if _summary_cache is not None:
        return _summary_cache

    conn = await _connect_info_schema()
    try:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT TABLE_NAME, "
                "GROUP_CONCAT(COLUMN_NAME ORDER BY ORDINAL_POSITION SEPARATOR ', ') AS cols "
                "FROM COLUMNS WHERE TABLE_SCHEMA = %s "
                "GROUP BY TABLE_NAME ORDER BY TABLE_NAME",
                (settings.DB_NAME,),
            )
            rows = await cur.fetchall()
    finally:
        conn.close()

    lines = [f"Database: {settings.DB_NAME}\n"]
    for row in rows:
        lines.append(f"- {row['TABLE_NAME']}: {row['cols']}")

    _summary_cache = "\n".join(lines)
    return _summary_cache


async def get_schema_for_tables(tables: list[str]) -> str:
    """
    Full CREATE TABLE DDL for the specified tables.
    Individual table DDLs are cached after first fetch.
    """
    if not tables:
        return ""

    missing = [t for t in tables if t not in _table_ddl_cache]
    if missing:
        conn = await _connect_info_schema()
        try:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                placeholders = ", ".join(["%s"] * len(missing))
                await cur.execute(
                    f"SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, "
                    f"COLUMN_KEY, EXTRA "
                    f"FROM COLUMNS "
                    f"WHERE TABLE_SCHEMA = %s AND TABLE_NAME IN ({placeholders}) "
                    f"ORDER BY TABLE_NAME, ORDINAL_POSITION",
                    [settings.DB_NAME] + missing,
                )
                rows = await cur.fetchall()
        finally:
            conn.close()

        table_cols: dict[str, list] = defaultdict(list)
        for row in rows:
            table_cols[row["TABLE_NAME"]].append(row)

        for tname, cols in table_cols.items():
            col_lines = []
            for col in cols:
                parts = [f"  `{col['COLUMN_NAME']}` {col['COLUMN_TYPE']}"]
                if col["IS_NULLABLE"] == "NO":
                    parts.append("NOT NULL")
                if col["COLUMN_KEY"] == "PRI":
                    parts.append("PRIMARY KEY")
                if col["EXTRA"]:
                    parts.append(col["EXTRA"].upper())
                col_lines.append(" ".join(parts))
            _table_ddl_cache[tname] = (
                f"CREATE TABLE `{tname}` (\n"
                + ",\n".join(col_lines)
                + "\n);"
            )

    return "\n\n".join(_table_ddl_cache[t] for t in tables if t in _table_ddl_cache)


async def load_full_schema() -> str:
    """Load full DDL for every table — called on startup to warm the cache."""
    tables = await get_all_table_names()
    return await get_schema_for_tables(tables)


def invalidate_schema_cache() -> None:
    global _summary_cache
    _summary_cache = None
    _table_ddl_cache.clear()
