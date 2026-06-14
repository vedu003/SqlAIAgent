import logging

from fastapi import APIRouter, HTTPException, status

from app.agent.graph import sql_agent_graph
from app.agent.state import AgentState
from app.models.schemas import QueryRequest, QueryResponse, SchemaResponse
from app.schema_loader import invalidate_schema_cache, load_full_schema

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["query"])


@router.post("/query", response_model=QueryResponse)
async def run_query(body: QueryRequest) -> QueryResponse:
    """
    Run the 6-node LangGraph pipeline:
      Table Router → Schema Fetcher → SQL Generator → Validator (retry loop) → Executor → Formatter
    The AI model only ever sees schema DDL — no actual row data.
    """
    initial_state: AgentState = {
        "question": body.question,
        "max_rows": body.max_rows,
        "relevant_tables": [],
        "schema_ddl": "",
        "sql": "",
        "sql_error": None,
        "retry_count": 0,
        "rows": [],
        "row_count": 0,
        "truncated": False,
        "formatted_answer": "",
    }

    try:
        result: AgentState = await sql_agent_graph.ainvoke(initial_state)
    except Exception as exc:
        logger.exception("Agent graph execution failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent execution error: {exc}",
        )

    return QueryResponse(
        question=result["question"],
        relevant_tables=result.get("relevant_tables", []),
        sql=result.get("sql", ""),
        rows=result.get("rows", []),
        row_count=result.get("row_count", 0),
        truncated=result.get("truncated", False),
        formatted_answer=result.get("formatted_answer", ""),
        sql_error=result.get("sql_error"),
    )


@router.get("/schema", response_model=SchemaResponse)
async def get_schema() -> SchemaResponse:
    """Return the full schema DDL (what the AI agent works from)."""
    schema = await load_full_schema()
    return SchemaResponse(schema_ddl=schema, table_count=schema.count("CREATE TABLE"))


@router.post("/schema/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh_schema() -> None:
    """Force-reload the schema cache from INFORMATION_SCHEMA."""
    invalidate_schema_cache()
    await load_full_schema()
