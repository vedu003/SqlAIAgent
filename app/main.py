import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import close_pool, execute_select, get_pool
from app.models.schemas import HealthResponse
from app.routers.query import router as query_router
from app.schema_loader import get_schema_summary, load_full_schema

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up — connecting to MySQL and warming schema caches...")
    await get_pool()
    await load_full_schema()    # warms per-table DDL cache
    await get_schema_summary()  # warms compact summary cache
    logger.info("Ready. Model: %s  DB: %s", settings.OLLAMA_MODEL, settings.DB_NAME)
    yield
    logger.info("Shutting down...")
    await close_pool()


app = FastAPI(
    title="SQL AI Agent",
    description=(
        "LangGraph + Qwen3:32B (Ollama) NL→SQL agent. "
        "6-node pipeline: Table Router → Schema Fetcher → SQL Generator "
        "→ Validator (retry) → Executor → Result Formatter. "
        "The AI model only ever sees schema DDL — zero row data sent to Ollama."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(query_router)


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health() -> HealthResponse:
    try:
        await execute_select("SELECT 1 AS ok", max_rows=1)
        db_ok = True
    except Exception:
        db_ok = False
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        db_connected=db_ok,
        ollama_model=settings.OLLAMA_MODEL,
    )
