from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..review_loop import TRACK_ENTITY_CONFIDENCE_THRESHOLD, build_correction_record
from .review_state import ReviewGraphState


def _deps_runtime_name(deps: Any) -> str:
    value = getattr(deps, "runtime_name", None)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "langgraph"


def _append_timeline(
    store: Any,
    case_id: str,
    entry_type: str,
    payload: dict[str, Any],
    *,
    agent_role: str,
    runtime: str,
) -> None:
    try:
        store.append_timeline_entry(
            case_id,
            entry_type,
            payload,
            agent_role=agent_role,
            runtime=runtime,
        )
    except TypeError:
        # Legacy test doubles that don't accept metadata kwargs.
        store.append_timeline_entry(case_id, entry_type, payload)


def _record_action_dispatch(
    store: Any,
    *,
    case_id: str,
    edge_id: str,
    event_id: str | None,
    action_type: str,
    payload: dict[str, Any],
    response: dict[str, Any],
    runtime: str,
) -> None:
    recorder = getattr(store, "record_action_dispatch", None)
    if not callable(recorder):
        return
    try:
        recorder(
            case_id=case_id,
            edge_id=edge_id,
            event_id=event_id,
            action_type=action_type,
            payload=payload or {},
            response=response,
            runtime=runtime,
        )
    except Exception:
        # Never mask action dispatch on bookkeeping failure.
        pass


LOW_SIGNAL_LABELS = {"unknown", "other", "uncertain", "unclassified"}


def _normalize_levels(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    levels: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            levels.append(item.strip())
    return levels


def _is_evidence_thin(lightweight_evidence: Any) -> bool:
    if not isinstance(lightweight_evidence, dict):
        return True
    if not lightweight_evidence:
        return True
    signal_count = 0
    for value in lightweight_evidence.values():
        if isinstance(value, (list, tuple, set)):
            signal_count += len(value)
        elif isinstance(value, dict):
            signal_count += len(value)
        elif value not in (None, "", False):
            signal_count += 1
    return signal_count < 2


def _should_request_context(*, edge_label: str, event_payload: dict[str, Any]) -> bool:
    if edge_label.strip().lower() in LOW_SIGNAL_LABELS:
        return True
    lightweight = event_payload.get("lightweight_evidence", {})
    return _is_evidence_thin(lightweight)


def _context_request_is_pending(
    *,
    store: Any,
    case_id: str,
    event_id: str,
    evidence_id: str,
) -> bool:
    store_check = getattr(store, "has_pending_context_request", None)
    if callable(store_check):
        try:
            return bool(store_check(case_id, event_id=event_id, evidence_id=evidence_id))
        except Exception:
            return False

    timeline_provider = getattr(store, "list_case_timeline", None)
    if not callable(timeline_provider):
        return False

    try:
        timeline = timeline_provider(case_id, limit=200)
    except TypeError:
        timeline = timeline_provider(case_id)
    except Exception:
        return False
    if not isinstance(timeline, list):
        return False

    def pending_from_chronological_entries(entries: list[Any]) -> bool:
        latest_matching_request_index: int | None = None
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            if entry.get("entry_type") != "context_requested":
                continue
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                continue
            if payload.get("event_id") == event_id and payload.get("evidence_id") == evidence_id:
                latest_matching_request_index = index

        if latest_matching_request_index is None:
            return False

        # Stop repeated requests until something new is ingested/attached for the case.
        for entry in entries[latest_matching_request_index + 1 :]:
            if not isinstance(entry, dict):
                continue
            entry_type = entry.get("entry_type")
            if entry_type in {"event_ingested", "context_received", "context_attached"}:
                return False
        return True

    # Prefer explicit ordering when `created_at` is available. Otherwise, defend against
    # reverse-chronological providers by requiring consistent results in both orientations.
    has_created_at = any(
        isinstance(entry, dict) and isinstance(entry.get("created_at"), str) and entry.get("created_at")
        for entry in timeline
    )
    if has_created_at:
        sortable: list[tuple[str, str, int, dict[str, Any]]] = []
        undated: list[dict[str, Any]] = []
        for index, entry in enumerate(timeline):
            if not isinstance(entry, dict):
                continue
            created_at = entry.get("created_at")
            if not isinstance(created_at, str) or not created_at:
                undated.append(entry)
                continue
            timeline_id = entry.get("timeline_id")
            timeline_id_str = timeline_id if isinstance(timeline_id, str) else ""
            sortable.append((created_at, timeline_id_str, index, entry))
        sortable.sort(key=lambda item: (item[0], item[1], item[2]))
        chronological = [item[3] for item in sortable]
        if not undated:
            return pending_from_chronological_entries(chronological)

        # Mixed timestamp quality is ambiguous. Only report pending when request remains
        # pending across plausible placements of undated entries around dated events.
        pending_if_undated_first = pending_from_chronological_entries(undated + chronological)
        pending_if_undated_last = pending_from_chronological_entries(chronological + undated)
        return pending_if_undated_first and pending_if_undated_last

    pending_forward = pending_from_chronological_entries(timeline)
    pending_reversed = pending_from_chronological_entries(list(reversed(timeline)))
    return pending_forward and pending_reversed


async def load_case_snapshot(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    """Load case facts from the business store and derive minimal routing fields."""
    store = getattr(deps, "store")
    case_id = state["case_id"]

    case = store.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    events = store.list_case_events(case_id)
    if not events:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_EVENTS_NOT_FOUND",
                "message": f"Case `{case_id}` has no events to review.",
            },
        )
    correlation = store.build_correlation_summary(case_id)

    primary_event: dict[str, Any] = events[0] if events else {}
    event_payload = primary_event.get("event", {}) if isinstance(primary_event, dict) else {}
    if not isinstance(event_payload, dict):
        event_payload = {}

    edge_assessment = event_payload.get("edge_assessment", {})
    if not isinstance(edge_assessment, dict):
        edge_assessment = {}
    retrieval_handle = event_payload.get("retrieval_handle", {})
    if not isinstance(retrieval_handle, dict):
        retrieval_handle = {}

    edge_label = str(edge_assessment.get("edge_label", "Unknown"))
    available_levels = _normalize_levels(retrieval_handle.get("available_levels", []))
    evidence_id = retrieval_handle.get("evidence_id")
    retrieval_ready = (
        isinstance(evidence_id, str) and bool(evidence_id.strip()) and bool(available_levels)
    )

    context_pending = False
    if retrieval_ready and isinstance(evidence_id, str) and isinstance(primary_event, dict):
        event_id = primary_event.get("event_id")
        if isinstance(event_id, str) and event_id.strip():
            context_pending = _context_request_is_pending(
                store=store,
                case_id=case_id,
                event_id=event_id.strip(),
                evidence_id=evidence_id.strip(),
            )

    return {
        **dict(state),
        "case_snapshot": case or {},
        "events": events,
        "correlation": correlation,
        "primary_event": primary_event,
        "edge_label": edge_label,
        "retrieval_ready": retrieval_ready,
        "context_pending": context_pending,
    }


def evaluate_context_need(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    """Pure decision node: decide whether to request more context before LLM review."""
    _ = deps
    edge_label = str(state.get("edge_label", "Unknown"))
    retrieval_ready = bool(state.get("retrieval_ready", False))
    context_pending = bool(state.get("context_pending", False))

    primary_event = state.get("primary_event", {})
    event_payload: dict[str, Any] = {}
    if isinstance(primary_event, dict):
        raw_payload = primary_event.get("event", {})
        if isinstance(raw_payload, dict):
            event_payload = raw_payload

    if retrieval_ready and not context_pending and _should_request_context(
        edge_label=edge_label,
        event_payload=event_payload,
    ):
        return {**dict(state), "decision": "request_more_context"}
    return {**dict(state), "decision": "continue_review"}


def route_after_context_check(state: ReviewGraphState, deps: Any) -> str:
    """Return the next node name after the context decision."""
    _ = deps
    decision = str(state.get("decision", "")).strip().lower()
    if decision == "request_more_context":
        return "request_context"
    return "review_with_llm"


def _build_review_context(correlation: dict[str, Any]) -> dict[str, Any]:
    edge_ids = sorted(str(edge_id) for edge_id in correlation.get("edge_ids", []) if str(edge_id).strip())
    signal_rows = correlation.get("cross_edge_signals", []) or []
    highlights = [
        {
            "signal_type": item["signal_type"],
            "signal_value": item["signal_value"],
            "edge_ids": item["edge_ids"],
        }
        for item in signal_rows[:3]
        if isinstance(item, dict)
    ]
    review_scope = "cross_edge" if len(edge_ids) >= 2 or bool(highlights) else "single_edge"
    return {
        "review_scope": review_scope,
        "correlated_edge_ids": edge_ids,
        "signal_count": int(correlation.get("cross_edge_signal_count", 0)),
        "top_signals": highlights,
    }


def _tracking_entity(primary_event: dict[str, Any]) -> str | None:
    flow_summary = primary_event.get("event", {}).get("flow_summary", {})
    if not isinstance(flow_summary, dict):
        return None
    for key in ("dst_ip", "src_ip", "dst_host", "src_host"):
        value = flow_summary.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _normalize_case_analysis(
    *,
    llm_result: dict[str, Any],
    edge_label: str,
    edge_confidence: Any,
    correlation: dict[str, Any],
) -> dict[str, Any]:
    analysis = llm_result.get("analysis", {})
    if not isinstance(analysis, dict):
        analysis = {}

    confidence = analysis.get("confidence", edge_confidence)
    if isinstance(confidence, int):
        confidence = float(confidence)
    if not isinstance(confidence, float):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    final_label = analysis.get("final_label")
    if not isinstance(final_label, str) or not final_label.strip():
        final_label = edge_label
    else:
        final_label = final_label.strip()

    reason = analysis.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        reason = str(analysis.get("summary", "")).strip() or "Case reviewed with available evidence."

    normalized = {
        "final_label": final_label,
        "confidence": confidence,
        "reason": reason,
        "retrieved_context_summary": analysis.get("retrieved_context_summary", {}),
        "model_versions": analysis.get("model_versions", {}),
        "requires_more_context": bool(analysis.get("requires_more_context", False)),
    }
    if not isinstance(normalized["retrieved_context_summary"], dict):
        normalized["retrieved_context_summary"] = {}
    if not normalized["retrieved_context_summary"] and correlation:
        normalized["retrieved_context_summary"] = correlation
    if not isinstance(normalized["model_versions"], dict):
        normalized["model_versions"] = {}
    model = llm_result.get("model")
    if isinstance(model, str) and model.strip():
        normalized["model_versions"] = {
            **normalized["model_versions"],
            "central": model.strip(),
        }
    return normalized


async def request_context(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    store = getattr(deps, "store")
    edge_client = getattr(deps, "edge_client")

    case_id = state["case_id"]
    primary_event = state.get("primary_event", {})
    if not isinstance(primary_event, dict):
        primary_event = {}

    event_payload = primary_event.get("event", {})
    if not isinstance(event_payload, dict):
        event_payload = {}
    retrieval_handle = event_payload.get("retrieval_handle", {})
    if not isinstance(retrieval_handle, dict):
        retrieval_handle = {}

    available_levels = _normalize_levels(retrieval_handle.get("available_levels", []))
    evidence_id = retrieval_handle.get("evidence_id")
    if not available_levels or not isinstance(evidence_id, str) or not evidence_id.strip():
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "CONTEXT_REQUEST_UNAVAILABLE",
                "message": "Case does not include a retrieval handle for requesting more context.",
            },
        )
    if not isinstance(primary_event.get("edge_id"), str) or not isinstance(primary_event.get("event_id"), str):
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "CASE_EVENT_INVALID",
                "message": "Primary event is missing required identifiers.",
            },
        )

    runtime_name = _deps_runtime_name(deps)
    level = available_levels[0]
    context = await edge_client.request_context(
        edge_id=primary_event["edge_id"],
        event_id=primary_event["event_id"],
        evidence_id=evidence_id.strip(),
        level=level,
    )
    _append_timeline(
        store,
        case_id,
        "context_requested",
        {
            "reason": "edge_signal_low",
            "edge_id": primary_event["edge_id"],
            "event_id": primary_event["event_id"],
            "evidence_id": evidence_id.strip(),
            "level": level,
            "response": context,
        },
        agent_role="review",
        runtime=runtime_name,
    )

    action_response = await edge_client.dispatch_action(
        edge_id=primary_event["edge_id"],
        action_type="increase_observation",
        case_id=case_id,
        event_id=primary_event["event_id"],
        payload={},
    )
    _append_timeline(
        store,
        case_id,
        "edge_action_dispatched",
        {
            "action_type": "increase_observation",
            "edge_id": primary_event["edge_id"],
            "event_id": primary_event["event_id"],
            "response": action_response,
        },
        agent_role="action",
        runtime=runtime_name,
    )
    _record_action_dispatch(
        store,
        case_id=case_id,
        edge_id=primary_event["edge_id"],
        event_id=primary_event["event_id"],
        action_type="increase_observation",
        payload={},
        response=action_response,
        runtime=runtime_name,
    )

    final_review = {
        "case_id": case_id,
        "decision": "request_more_context",
        "context": context,
    }
    # Explicitly clear pending edge follow-up action to avoid dispatching stale actions
    # when resuming from a prior checkpoint.
    return {
        **dict(state),
        "retrieved_context": context,
        "final_review": final_review,
        "pending_edge_action": None,
    }


async def review_with_llm(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    llm_client = getattr(deps, "llm_client")

    case = state.get("case_snapshot", {}) or {}
    events = state.get("events", []) or []
    correlation = state.get("correlation", {}) or {}
    edge_label = str(state.get("edge_label", "Unknown"))

    llm_result = await llm_client.analyze(
        scope="case",
        question="Review this case, confirm or correct the edge label, and summarize impact.",
        intel_bundle={
            "case": case,
            "events": [event.get("event", {}) for event in events if isinstance(event, dict)],
            "correlation": correlation,
        },
    )
    return {**dict(state), "llm_result": llm_result}


async def persist_resolution(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    store = getattr(deps, "store")
    edge_client = getattr(deps, "edge_client")

    case_id = state["case_id"]
    case = state.get("case_snapshot", {}) or {}
    correlation = state.get("correlation", {}) or {}
    primary_event = state.get("primary_event", {}) or {}
    if not isinstance(primary_event, dict):
        primary_event = {}

    llm_result = state.get("llm_result", {}) or {}
    if not isinstance(llm_result, dict):
        llm_result = {}

    event_payload = primary_event.get("event", {})
    if not isinstance(event_payload, dict):
        event_payload = {}
    edge_assessment = event_payload.get("edge_assessment", {})
    if not isinstance(edge_assessment, dict):
        edge_assessment = {}
    retrieval_handle = event_payload.get("retrieval_handle", {})
    if not isinstance(retrieval_handle, dict):
        retrieval_handle = {}

    edge_label = str(state.get("edge_label", "Unknown"))
    evidence_id = retrieval_handle.get("evidence_id")
    available_levels = _normalize_levels(retrieval_handle.get("available_levels", []))
    retrieval_ready = bool(state.get("retrieval_ready", False))
    context_pending = bool(state.get("context_pending", False))

    analysis = _normalize_case_analysis(
        llm_result=llm_result,
        edge_label=edge_label,
        edge_confidence=edge_assessment.get("edge_confidence"),
        correlation=correlation,
    )

    runtime_name = _deps_runtime_name(deps)
    if analysis.get("requires_more_context") and retrieval_ready and not context_pending:
        if not available_levels or not isinstance(evidence_id, str) or not evidence_id.strip():
            raise HTTPException(
                status_code=409,
                detail={
                    "error_code": "CONTEXT_REQUEST_UNAVAILABLE",
                    "message": "LLM requested more context, but the case has no retrieval handle.",
                },
            )
        level = available_levels[0]
        context = await edge_client.request_context(
            edge_id=primary_event["edge_id"],
            event_id=primary_event["event_id"],
            evidence_id=evidence_id.strip(),
            level=level,
        )
        _append_timeline(
            store,
            case_id,
            "context_requested",
            {
                "reason": "llm_requires_more_context",
                "edge_id": primary_event["edge_id"],
                "event_id": primary_event["event_id"],
                "evidence_id": evidence_id.strip(),
                "level": level,
                "response": context,
            },
            agent_role="review",
            runtime=runtime_name,
        )
        action_response = await edge_client.dispatch_action(
            edge_id=primary_event["edge_id"],
            action_type="increase_observation",
            case_id=case_id,
            event_id=primary_event["event_id"],
            payload={},
        )
        _append_timeline(
            store,
            case_id,
            "edge_action_dispatched",
            {
                "action_type": "increase_observation",
                "edge_id": primary_event["edge_id"],
                "event_id": primary_event["event_id"],
                "response": action_response,
            },
            agent_role="action",
            runtime=runtime_name,
        )
        _record_action_dispatch(
            store,
            case_id=case_id,
            edge_id=primary_event["edge_id"],
            event_id=primary_event["event_id"],
            action_type="increase_observation",
            payload={},
            response=action_response,
            runtime=runtime_name,
        )
        final_review = {
            "case_id": case_id,
            "decision": "request_more_context",
            "context": context,
        }
        # Explicitly clear pending edge follow-up action to avoid dispatching stale actions
        # when resuming from a prior checkpoint.
        return {
            **dict(state),
            "retrieved_context": context,
            "final_review": final_review,
            "pending_edge_action": None,
        }

    store.resolve_case(
        case_id,
        final_label=analysis["final_label"],
        final_confidence=analysis["confidence"],
        resolution_reason=analysis["reason"],
    )
    decision = "confirm" if analysis["final_label"] == edge_label else "correct"
    review_context = _build_review_context(correlation)
    _append_timeline(
        store,
        case_id,
        "case_reviewed",
        {
            "decision": decision,
            "final_label": analysis["final_label"],
            "final_confidence": analysis["confidence"],
            "resolution_reason": analysis["reason"],
            **review_context,
        },
        agent_role="review",
        runtime=runtime_name,
    )
    if decision == "correct":
        store.insert_correction(build_correction_record(case, primary_event, analysis))

    pending_edge_action: dict[str, Any] | None = None
    tracking_entity = _tracking_entity(primary_event)
    if (
        analysis["confidence"] >= TRACK_ENTITY_CONFIDENCE_THRESHOLD
        and tracking_entity
        and bool(retrieval_handle.get("supports_followup_tracking"))
    ):
        pending_edge_action = {
            "action_type": "track_entity",
            "payload": {"entity": tracking_entity},
        }

    final_review = {
        "case_id": case_id,
        "decision": decision,
        "final_label": analysis["final_label"],
        "final_confidence": analysis["confidence"],
        "reason": analysis["reason"],
        "context": review_context,
    }
    return {
        **dict(state),
        "final_review": final_review,
        "pending_edge_action": pending_edge_action or {},
    }


async def dispatch_followup_action(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    store = getattr(deps, "store")
    edge_client = getattr(deps, "edge_client")

    case_id = state["case_id"]
    primary_event = state.get("primary_event", {}) or {}
    if not isinstance(primary_event, dict):
        primary_event = {}

    pending = state.get("pending_edge_action", {}) or {}
    if not isinstance(pending, dict) or not pending:
        return dict(state)

    action_type = pending.get("action_type")
    payload = pending.get("payload")
    if not isinstance(action_type, str) or not isinstance(payload, dict):
        return dict(state)

    runtime_name = _deps_runtime_name(deps)
    response = await edge_client.dispatch_action(
        edge_id=primary_event["edge_id"],
        action_type=action_type,
        case_id=case_id,
        event_id=primary_event["event_id"],
        payload=payload,
    )
    _append_timeline(
        store,
        case_id,
        "edge_action_dispatched",
        {
            "action_type": action_type,
            "edge_id": primary_event["edge_id"],
            "event_id": primary_event["event_id"],
            "response": response,
        },
        agent_role="action",
        runtime=runtime_name,
    )
    _record_action_dispatch(
        store,
        case_id=case_id,
        edge_id=primary_event["edge_id"],
        event_id=primary_event["event_id"],
        action_type=action_type,
        payload=payload,
        response=response,
        runtime=runtime_name,
    )
    return dict(state)


def build_api_response(state: ReviewGraphState, deps: Any) -> ReviewGraphState:
    _ = deps
    final_review = state.get("final_review")
    if isinstance(final_review, dict) and final_review:
        return dict(state)
    raise HTTPException(
        status_code=500,
        detail={
            "error_code": "REVIEW_GRAPH_INCOMPLETE",
            "message": "Review graph did not produce a final review payload.",
        },
    )
