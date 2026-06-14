"""
LangGraph node functions.
Each function accepts AgentState and returns a partial-state update dict.

Pipeline:
  [1] table_router   — Qwen3 picks relevant tables from compact schema summary
  [2] schema_fetcher — fetches full DDL for those tables only
  [3] sql_generator  — Qwen3 writes the SELECT query
  [4] validator      — EXPLAIN dry-run; loops back to [3] on failure (max MAX_RETRIES)
  [5] executor       — runs the query on MySQL (read-only user recommended)
  [6] result_formatter — Qwen3 writes a human-readable summary of the results
"""
import json
import logging
import re

from app.agent.ollama_client import chat
from app.agent.prompts import (
    build_formatter_prompt,
    build_router_prompt,
    build_sql_generator_prompt,
)
from app.agent.state import AgentState
from app.database import execute_select, explain_query
from app.schema_loader import get_all_table_names, get_schema_for_tables, get_schema_summary

logger = logging.getLogger(__name__)


# ─── Node 1: Table Router ────────────────────────────────────────────────────

async def table_router_node(state: AgentState) -> dict:
    logger.info("[1] Table Router — question: %s", state["question"])
    schema_summary = await get_schema_summary()
    system, user = build_router_prompt(state["question"], schema_summary)
    response = await chat(system, user, temperature=0.0)

    all_tables = set(await get_all_table_names())
    tables: list[str] = []

    match = re.search(r"\[.*?\]", response, re.DOTALL)
    if match:
        try:
            candidates = json.loads(match.group())
            tables = [t for t in candidates if isinstance(t, str) and t in all_tables]
        except json.JSONDecodeError:
            pass

    if not tables:
        logger.warning("[1] Router returned no valid tables — falling back to full schema")
        tables = sorted(all_tables)

    logger.info("[1] Relevant tables: %s", tables)
    return {"relevant_tables": tables}


# ─── Node 2: Schema Fetcher ──────────────────────────────────────────────────

async def schema_fetcher_node(state: AgentState) -> dict:
    logger.info("[2] Schema Fetcher — tables: %s", state["relevant_tables"])
    schema_ddl = await get_schema_for_tables(state["relevant_tables"])
    return {"schema_ddl": schema_ddl}


# ─── Node 3: SQL Generator ───────────────────────────────────────────────────

_DANGEROUS_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER",
    "TRUNCATE", "GRANT", "REVOKE", "EXECUTE", "CALL",
    "LOAD", "OUTFILE", "DUMPFILE",
}


def _is_safe_select(sql: str) -> tuple[bool, str]:
    normalized = sql.strip().upper()
    if not normalized.startswith("SELECT"):
        return False, "Query does not start with SELECT."
    for kw in _DANGEROUS_KEYWORDS:
        if re.search(rf"\b{kw}\b", normalized):
            return False, f"Forbidden keyword detected: {kw}"
    return True, ""


def _extract_sql(text: str) -> str:
    """Strip markdown code fences if the model wraps output despite instructions."""
    text = text.strip()
    match = re.search(r"```(?:sql)?\s*([\s\S]+?)```", text, re.IGNORECASE)
    return match.group(1).strip() if match else text


async def sql_generator_node(state: AgentState) -> dict:
    retry = state.get("retry_count", 0)
    logger.info("[3] SQL Generator — attempt %d", retry + 1)

    system, user = build_sql_generator_prompt(
        state["question"],
        state["schema_ddl"],
        state.get("sql_error"),
    )
    response = await chat(system, user, temperature=0.1)
    sql = _extract_sql(response)
    logger.info("[3] Generated SQL: %.300s", sql)

    safe, reason = _is_safe_select(sql)
    if not safe:
        return {"sql": sql, "sql_error": f"Safety check failed: {reason}"}

    return {"sql": sql, "sql_error": None}


# ─── Node 4: Validator ───────────────────────────────────────────────────────

async def validator_node(state: AgentState) -> dict:
    logger.info("[4] Validator")

    # Safety check already failed in the generator — just bump the counter
    if state.get("sql_error"):
        return {"retry_count": state.get("retry_count", 0) + 1}

    is_valid, error = await explain_query(state["sql"])
    if is_valid:
        logger.info("[4] EXPLAIN passed")
        return {"sql_error": None}

    logger.warning("[4] EXPLAIN failed: %s", error)
    return {
        "sql_error": error,
        "retry_count": state.get("retry_count", 0) + 1,
    }


# ─── Node 5: Executor ────────────────────────────────────────────────────────

async def executor_node(state: AgentState) -> dict:
    logger.info("[5] Executor — %s", state["sql"][:200])
    rows = await execute_select(state["sql"], max_rows=state["max_rows"])
    truncated = len(rows) == state["max_rows"]
    logger.info("[5] %d rows returned (truncated=%s)", len(rows), truncated)
    return {"rows": rows, "row_count": len(rows), "truncated": truncated}


# ─── Node 6: Result Formatter ────────────────────────────────────────────────

async def result_formatter_node(state: AgentState) -> dict:
    logger.info("[6] Result Formatter")
    system, user = build_formatter_prompt(
        question=state["question"],
        sql=state.get("sql", ""),
        rows=state.get("rows", []),
        row_count=state.get("row_count", 0),
        truncated=state.get("truncated", False),
        sql_error=state.get("sql_error"),
    )
    answer = await chat(system, user, temperature=0.3)
    return {"formatted_answer": answer}
