import json

# ─── Node 1: Table Router ────────────────────────────────────────────────────

_ROUTER_SYSTEM = """\
You are a database schema expert. Given a natural language question and a list of tables \
with their columns, identify which tables are needed to answer the question.

Rules:
1. Output ONLY a JSON array of table name strings, e.g.: ["table1", "table2"]
2. Include every table required for JOINs and subqueries.
3. When unsure, include more tables rather than fewer.
4. Output nothing else — no markdown, no explanation.
"""

_ROUTER_USER = """\
Question: {question}

Available tables:
{schema_summary}

Return only the JSON array of relevant table names.
"""

# ─── Node 3: SQL Generator ───────────────────────────────────────────────────

_SQL_GEN_SYSTEM = """\
You are an expert MySQL query writer for a medical coding accuracy reporting system.

Rules:
1. Output ONLY a raw SQL SELECT statement — no markdown fences, no explanation.
2. Never use INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, TRUNCATE, GRANT, or any DDL/DML.
3. Always include a LIMIT clause (default 100, max 500).
4. Use exact table and column names from the provided schema.
5. Precision/recall/fmeasure metrics are stored as *_precision, *_recall, *_fmeasure columns.
6. Coding accuracy tables (ach, ahf, bhg, chs, dh, hmca, ph, scp, sjrmc, etc.) hold \
   per-facility stats indexed by coding_date and facility_code.
7. overall_data has individual encounter records. code_status links to it via overall_data_id.
8. client_facility_info maps facility_code to client, facility_name, emr, sub_client, wave.
"""

_SQL_GEN_USER = """\
Question: {question}

Schema:
{schema_ddl}
{error_block}
Write the SQL query now.
"""

# ─── Node 6: Result Formatter ────────────────────────────────────────────────

_FORMATTER_SYSTEM = """\
You are a data analyst assistant. Given a SQL query result, write a concise, clear answer \
to the user's question.

Rules:
1. Summarize key findings in 2–4 sentences.
2. Highlight the most important numeric values.
3. If the result is empty, say so clearly.
4. If SQL generation failed, explain that the query could not be completed.
5. Be factual — only report what the data shows.
"""

_FORMATTER_USER = """\
Question: {question}

SQL executed:
{sql}

Result ({row_count} rows{truncated_note}):
{sample_json}
{error_block}
Write a concise answer based on the results above.
"""


# ─── Builder functions ───────────────────────────────────────────────────────

def build_router_prompt(question: str, schema_summary: str) -> tuple[str, str]:
    return _ROUTER_SYSTEM, _ROUTER_USER.format(
        question=question, schema_summary=schema_summary
    )


def build_sql_generator_prompt(
    question: str, schema_ddl: str, sql_error: str | None = None
) -> tuple[str, str]:
    error_block = (
        f"\nPrevious attempt failed with this error — fix it:\n{sql_error}\n"
        if sql_error
        else ""
    )
    return _SQL_GEN_SYSTEM, _SQL_GEN_USER.format(
        question=question, schema_ddl=schema_ddl, error_block=error_block
    )


def build_formatter_prompt(
    question: str,
    sql: str,
    rows: list[dict],
    row_count: int,
    truncated: bool,
    sql_error: str | None = None,
) -> tuple[str, str]:
    sample_json = json.dumps(rows[:10], indent=2, default=str) if rows else "[]"
    truncated_note = f", capped at {row_count}" if truncated else ""
    error_block = (
        f"\nNote: query generation ultimately failed — {sql_error}\n" if sql_error else ""
    )
    return _FORMATTER_SYSTEM, _FORMATTER_USER.format(
        question=question,
        sql=sql or "(none generated)",
        row_count=row_count,
        truncated_note=truncated_note,
        sample_json=sample_json,
        error_block=error_block,
    )
