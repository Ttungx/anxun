from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .review_state import ReviewGraphState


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
