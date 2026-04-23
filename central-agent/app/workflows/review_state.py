from __future__ import annotations

from typing import Any, TypedDict


class ReviewGraphState(TypedDict, total=False):
    case_id: str
    decision: str
    case_snapshot: dict[str, Any]
    events: list[dict[str, Any]]
    correlation: dict[str, Any]
    primary_event: dict[str, Any]
    edge_label: str
    retrieval_ready: bool
    context_pending: bool
    retrieved_context: dict[str, Any]
    llm_result: dict[str, Any]
    final_review: dict[str, Any]
    pending_edge_action: dict[str, Any]

