from __future__ import annotations

import os
import uuid
from typing import Any, Protocol
from types import SimpleNamespace

from fastapi import HTTPException

from .review_loop import ReviewLoop


class CaseReviewRuntime(Protocol):
    async def review_case(self, case_id: str) -> dict[str, Any]: ...

SUPPORTED_REVIEW_RUNTIMES = frozenset({"legacy", "langgraph"})


def resolve_review_runtime_name() -> str:
    value = os.getenv("CENTRAL_AGENT_REVIEW_RUNTIME", "legacy").strip().lower()
    return value or "legacy"


def validate_review_runtime_name(runtime_name: str) -> str:
    normalized = (runtime_name or "").strip().lower() or "legacy"
    if normalized not in SUPPORTED_REVIEW_RUNTIMES:
        supported = ", ".join(sorted(SUPPORTED_REVIEW_RUNTIMES))
        raise ValueError(
            f"Unsupported CENTRAL_AGENT_REVIEW_RUNTIME: {normalized!r}. "
            f"Supported values: {supported}."
        )
    return normalized


def build_legacy_runtime(*, store: object, llm_client: object, edge_client: object) -> ReviewLoop:
    return ReviewLoop(
        store=store,
        llm_client=llm_client,
        edge_client=edge_client,
        runtime_name="legacy",
    )


def build_langgraph_runtime(
    *, store: object, llm_client: object, edge_client: object
) -> CaseReviewRuntime:
    checkpoint_db_path = os.getenv(
        "CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH",
        "/app/data/central-agent-review-checkpoints.db",
    ).strip() or "/app/data/central-agent-review-checkpoints.db"

    deps = SimpleNamespace(
        store=store,
        llm_client=llm_client,
        edge_client=edge_client,
        runtime_name="langgraph",
    )

    class LangGraphReviewRuntime:
        def __init__(self, *, thread_prefix: str = "case-review") -> None:
            self.thread_prefix = thread_prefix

        async def review_case(self, case_id: str) -> dict[str, Any]:
            try:
                from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
            except Exception as exc:  # pragma: no cover
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error_code": "REVIEW_RUNTIME_UNAVAILABLE",
                        "message": f"LangGraph is not available: {exc}",
                        "runtime": "langgraph",
                    },
                ) from exc

            from .workflows.review_graph import compile_review_workflow

            # Important: thread_id must be unique per invocation to avoid reusing stale
            # checkpoint state across independent review requests for the same case.
            thread_id = f"{self.thread_prefix}:{case_id}:{uuid.uuid4().hex}"
            config = {"configurable": {"thread_id": thread_id}}

            # AsyncSqliteSaver.from_conn_string returns an async context manager
            # in langgraph-checkpoint-sqlite 3.0.3.
            async with AsyncSqliteSaver.from_conn_string(checkpoint_db_path) as checkpointer:
                workflow = compile_review_workflow(deps=deps, checkpointer=checkpointer)
                final_state = await workflow.ainvoke({"case_id": case_id}, config=config)

            if isinstance(final_state, dict):
                final_review = final_state.get("final_review")
                if isinstance(final_review, dict) and final_review:
                    return final_review
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "REVIEW_GRAPH_INVALID_RESPONSE",
                    "message": "LangGraph review runtime did not produce a valid response payload.",
                    "runtime": "langgraph",
                },
            )

    return LangGraphReviewRuntime()
