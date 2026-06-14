from typing import Any, Optional, TypedDict


class AgentState(TypedDict):
    question: str
    max_rows: int
    # Node 1 — table router
    relevant_tables: list[str]
    # Node 2 — schema fetcher
    schema_ddl: str
    # Node 3 — sql generator (updated on retry)
    sql: str
    # Node 4 — validator
    sql_error: Optional[str]
    retry_count: int
    # Node 5 — executor
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    # Node 6 — result formatter
    formatted_answer: str
