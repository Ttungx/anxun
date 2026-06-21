from __future__ import annotations

from typing import Any, Protocol

from .review_loop import ReviewLoop


class CaseReviewRuntime(Protocol):
    async def review_case(self, case_id: str) -> dict[str, Any]: ...


# The LangGraph runtime was removed (Task 17). The runtime-switch layer is kept
# only as a thin shim during the /review migration onto CentralAgentRunner and
# will be collapsed once review_case delegates directly to the Runner.
SUPPORTED_REVIEW_RUNTIMES = frozenset({"legacy"})


def resolve_review_runtime_name() -> str:
    return "legacy"


def validate_review_runtime_name(runtime_name: str) -> str:
    normalized = (runtime_name or "").strip().lower() or "legacy"
    if normalized not in SUPPORTED_REVIEW_RUNTIMES:
        supported = ", ".join(sorted(SUPPORTED_REVIEW_RUNTIMES))
        raise ValueError(
            f"Unsupported CENTRAL_AGENT_REVIEW_RUNTIME: {normalized!r}. "
            f"Supported values: {supported}."
        )
    return normalized


def build_legacy_runtime(
    *,
    store: object,
    llm_client: object,
    edge_client: object,
    runner: object = None,
) -> ReviewLoop:
    return ReviewLoop(
        store=store,
        llm_client=llm_client,
        edge_client=edge_client,
        runtime_name="legacy",
        runner=runner,
    )
