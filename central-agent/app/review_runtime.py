from __future__ import annotations

import os
from typing import Any, Protocol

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
    return ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)


def build_langgraph_runtime(
    *, store: object, llm_client: object, edge_client: object
) -> CaseReviewRuntime:
    # Intentionally a placeholder in Task 2; Task 4 will add the real runtime.
    #
    # Returning a runtime object (instead of raising during selection) keeps the
    # failure at request-time with a controlled HTTPException payload.

    class _LangGraphPlaceholderRuntime:
        async def review_case(self, case_id: str) -> dict[str, Any]:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "REVIEW_RUNTIME_UNAVAILABLE",
                    "message": "LangGraph review runtime is not implemented yet.",
                    "runtime": "langgraph",
                },
            )

    return _LangGraphPlaceholderRuntime()
