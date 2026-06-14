from typing import Any, Optional

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=2000)
    max_rows: int = Field(default=100, ge=1, le=500)


class QueryResponse(BaseModel):
    question: str
    relevant_tables: list[str]
    sql: str
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    formatted_answer: str
    sql_error: Optional[str] = None


class SchemaResponse(BaseModel):
    schema_ddl: str
    table_count: int


class HealthResponse(BaseModel):
    status: str
    db_connected: bool
    ollama_model: str
