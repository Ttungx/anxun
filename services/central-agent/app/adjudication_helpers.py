from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from .llm_client import ExternalLLMClient
from .models import utc_now_iso


REVIEW_RUNTIME_NAME = "runner"


def extract_adjudication(
    *,
    result: Any,
    edge_label: str,
    edge_confidence: Any,
    correlation: dict[str, Any],
) -> dict[str, Any]:
    raw_label: Any = None
    raw_confidence: Any = None
    raw_reason: Any = None
    trace = getattr(result, "reasoning_trace", []) or []
    for entry in trace:
        if not isinstance(entry, dict) or entry.get("tool") != "resolve_case":
            continue
        arguments = entry.get("arguments")
        if not isinstance(arguments, dict):
            continue
        raw_label = arguments.get("final_label", raw_label)
        raw_confidence = arguments.get("confidence", raw_confidence)
        raw_reason = arguments.get("reason", raw_reason)

    if raw_label is None or raw_reason is None:
        parsed = _parse_adjudication_content(getattr(result, "reason", "") or "")
        if isinstance(parsed, dict):
            raw_label = raw_label or parsed.get("final_label")
            raw_confidence = (
                raw_confidence if raw_confidence is not None else parsed.get("confidence")
            )
            raw_reason = raw_reason or parsed.get("reason")

    llm_result = {
        "analysis": {
            "final_label": raw_label if isinstance(raw_label, str) else "",
            "confidence": (
                raw_confidence if isinstance(raw_confidence, (int, float)) else edge_confidence
            ),
            "reason": raw_reason if isinstance(raw_reason, str) else "",
        },
        "model": getattr(result, "model", None),
    }
    analysis = _normalize_case_analysis(
        llm_result=llm_result,
        edge_label=edge_label,
        edge_confidence=edge_confidence,
        correlation=correlation,
    )
    analysis["reasoning_trace"] = trace
    return analysis


def runner_recorded_correction(analysis: dict[str, Any]) -> bool:
    trace = analysis.get("reasoning_trace")
    if not isinstance(trace, list):
        return False
    for entry in trace:
        if not isinstance(entry, dict) or entry.get("tool") != "record_correction":
            continue
        finding = entry.get("finding")
        if isinstance(finding, dict) and "error" not in finding:
            return True
    return False


def build_review_context(correlation: dict[str, Any]) -> dict[str, Any]:
    edge_ids = sorted(
        str(edge_id) for edge_id in correlation.get("edge_ids", []) if str(edge_id).strip()
    )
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


def build_correction_record(
    case: dict[str, Any],
    primary_event: dict[str, Any],
    analysis: dict[str, Any],
) -> dict[str, Any]:
    event_payload = primary_event.get("event", {})
    edge_assessment = event_payload.get("edge_assessment", {})
    identity = event_payload.get("identity", {})
    return {
        "record_id": str(uuid4()),
        "case_id": case["case_id"],
        "event_id": primary_event["event_id"],
        "edge_id": primary_event["edge_id"],
        "flow_id": primary_event.get("flow_id") or identity.get("flow_id") or "unknown-flow",
        "edge_label": edge_assessment.get("edge_label", "Unknown"),
        "edge_confidence": edge_assessment.get("edge_confidence"),
        "central_label": analysis["final_label"],
        "central_confidence": analysis["confidence"],
        "correction_reason": analysis["reason"],
        "initial_evidence_summary": event_payload.get("lightweight_evidence", {}),
        "retrieved_context_summary": analysis.get("retrieved_context_summary", {}),
        "model_versions": analysis.get("model_versions", {}),
        "review_status": "confirmed",
        "created_at": utc_now_iso(),
    }


def append_review_timeline(
    store: Any,
    *,
    case_id: str,
    entry_type: str,
    payload: dict[str, Any],
    agent_role: str,
) -> None:
    append = store.append_timeline_entry
    try:
        append(
            case_id,
            entry_type,
            payload,
            agent_role=agent_role,
            runtime=REVIEW_RUNTIME_NAME,
        )
    except TypeError:
        append(case_id, entry_type, payload)


def _parse_adjudication_content(content: str) -> dict[str, Any] | None:
    stripped = ExternalLLMClient._strip_json_fence(content)
    try:
        parsed = json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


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
