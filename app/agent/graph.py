from langgraph.graph import END, StateGraph

from app.agent.nodes import (
    executor_node,
    result_formatter_node,
    schema_fetcher_node,
    sql_generator_node,
    table_router_node,
    validator_node,
)
from app.agent.state import AgentState
from app.config import settings


def _route_after_validator(state: AgentState) -> str:
    """
    Conditional edge after the Validator node:
      - no error            → executor
      - error + retries left → sql_generator  (loop back with error context)
      - error + no retries  → result_formatter (report failure gracefully)
    """
    if state.get("sql_error") is None:
        return "executor"
    if state.get("retry_count", 0) < settings.MAX_RETRIES:
        return "sql_generator"
    return "result_formatter"


def _build_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("table_router", table_router_node)
    workflow.add_node("schema_fetcher", schema_fetcher_node)
    workflow.add_node("sql_generator", sql_generator_node)
    workflow.add_node("validator", validator_node)
    workflow.add_node("executor", executor_node)
    workflow.add_node("result_formatter", result_formatter_node)

    workflow.set_entry_point("table_router")
    workflow.add_edge("table_router", "schema_fetcher")
    workflow.add_edge("schema_fetcher", "sql_generator")
    workflow.add_edge("sql_generator", "validator")
    workflow.add_conditional_edges(
        "validator",
        _route_after_validator,
        {
            "sql_generator": "sql_generator",   # retry loop
            "executor": "executor",             # happy path
            "result_formatter": "result_formatter",  # max retries exhausted
        },
    )
    workflow.add_edge("executor", "result_formatter")
    workflow.add_edge("result_formatter", END)

    return workflow.compile()


# Singleton — compiled once at import time
sql_agent_graph = _build_graph()
