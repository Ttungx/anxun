from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from .review_nodes import (
    build_api_response,
    dispatch_followup_action,
    evaluate_context_need,
    load_case_snapshot,
    persist_resolution,
    request_context,
    review_with_llm,
    route_after_context_check,
)
from .review_state import ReviewGraphState


def compile_review_workflow(*, deps: Any, checkpointer: Any):
    """Build and compile the review workflow.

    Notes:
    - We keep deps explicit (store/llm_client/edge_client) to preserve existing business
      truth in ReportStore and keep node functions easy to test.
    - The returned workflow is compiled with the provided checkpointer for durable
      execution state. Business facts still go to ReportStore.
    """
    graph: StateGraph = StateGraph(ReviewGraphState)

    # Important: keep wrappers for async nodes as `async def`. `functools.partial`
    # (and sync lambdas) can hide coroutine-ness and cause nodes to not be awaited.
    async def _load_case_snapshot(state: ReviewGraphState) -> ReviewGraphState:
        return await load_case_snapshot(state, deps)

    def _evaluate_context_need(state: ReviewGraphState) -> ReviewGraphState:
        return evaluate_context_need(state, deps)

    async def _request_context(state: ReviewGraphState) -> ReviewGraphState:
        return await request_context(state, deps)

    async def _review_with_llm(state: ReviewGraphState) -> ReviewGraphState:
        return await review_with_llm(state, deps)

    async def _persist_resolution(state: ReviewGraphState) -> ReviewGraphState:
        return await persist_resolution(state, deps)

    async def _dispatch_followup_action(state: ReviewGraphState) -> ReviewGraphState:
        return await dispatch_followup_action(state, deps)

    def _build_api_response(state: ReviewGraphState) -> ReviewGraphState:
        return build_api_response(state, deps)

    def _route_after_context_check(state: ReviewGraphState) -> str:
        return route_after_context_check(state, deps)

    graph.add_node("load_case_snapshot", _load_case_snapshot)
    graph.add_node("evaluate_context_need", _evaluate_context_need)
    graph.add_node("request_context", _request_context)
    graph.add_node("review_with_llm", _review_with_llm)
    graph.add_node("persist_resolution", _persist_resolution)
    graph.add_node("dispatch_followup_action", _dispatch_followup_action)
    graph.add_node("build_api_response", _build_api_response)

    graph.add_edge(START, "load_case_snapshot")
    graph.add_edge("load_case_snapshot", "evaluate_context_need")
    graph.add_conditional_edges(
        "evaluate_context_need",
        _route_after_context_check,
        {
            "request_context": "request_context",
            "review_with_llm": "review_with_llm",
        },
    )
    graph.add_edge("request_context", "build_api_response")
    graph.add_edge("review_with_llm", "persist_resolution")
    graph.add_edge("persist_resolution", "dispatch_followup_action")
    graph.add_edge("dispatch_followup_action", "build_api_response")
    graph.add_edge("build_api_response", END)

    return graph.compile(checkpointer=checkpointer)
