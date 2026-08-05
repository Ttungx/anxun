from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

STRUCTURED_CONTEXT_LEVELS = ("summary_plus", "evidence_plus", "correlated_flows")


def _derive_risk_level(threat_count: int) -> str:
    if threat_count >= 3:
        return "high"
    if threat_count >= 1:
        return "medium"
    return "low"


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_finite_float(value: Any) -> float | None:
    numeric = _as_float(value)
    if numeric is None or not math.isfinite(numeric):
        return None
    return numeric


def _as_non_negative_int(value: Any, *, fallback: int) -> int:
    numeric = _as_float(value)
    if numeric is None or not math.isfinite(numeric):
        return max(fallback, 0)
    return max(int(numeric), 0)


def _as_optional_non_negative_int(value: Any) -> int | None:
    numeric = _as_float(value)
    if numeric is None or not math.isfinite(numeric) or numeric < 0:
        return None
    return int(numeric)


def _as_optional_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _as_non_empty_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_label(value: Any, *, fallback: str = "Unknown") -> str:
    if isinstance(value, str):
        value = value.strip()
        if value:
            return value
        return fallback
    if value is None:
        return fallback
    normalized = str(value).strip()
    return normalized or fallback


def _normalize_available_levels(levels: list[str]) -> list[str]:
    requested = {level for level in levels if isinstance(level, str)}
    return [level for level in STRUCTURED_CONTEXT_LEVELS if level in requested]


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _select_primary_incident(incidents: Any, flow_id: str) -> dict[str, Any]:
    if not isinstance(incidents, list):
        return {}

    first_incident: dict[str, Any] | None = None
    for incident in incidents:
        incident_data = _as_mapping(incident)
        if not incident_data:
            continue
        if first_incident is None:
            first_incident = incident_data
        if flow_id in (incident_data.get("supporting_threat_ids") or []):
            return incident_data

    return first_incident or {}


def build_edge_report_payload(
    result: dict[str, Any],
    *,
    edge_id: str,
    max_time_window: int,
    max_packet_count: int,
    max_token_length: int,
) -> dict[str, Any]:
    meta = _as_mapping(result.get("meta"))
    statistics = _as_mapping(result.get("statistics"))
    metrics = _as_mapping(result.get("metrics"))
    threats = result.get("threats") or []
    incidents = result.get("incidents") or []
    threat_count = _as_non_negative_int(statistics.get("anomaly_flows_detected"), fallback=len(threats))

    # Derive headline from the top incident if available, else from threat count
    headline = f"{threat_count} threat(s) detected on {edge_id}"
    if incidents and isinstance(incidents[0], dict):
        headline = str(incidents[0].get("headline") or headline)

    mapped_threats = []
    for threat in threats:
        threat_data = _as_mapping(threat)
        classification = _as_mapping(threat_data.get("classification"))
        primary_label = classification.get("primary_label") or "Unknown"
        secondary_label = classification.get("secondary_label")
        raw_confidence = classification.get("confidence")
        normalized_confidence = None
        if raw_confidence not in (None, ""):
            try:
                normalized_confidence = float(raw_confidence)
            except (TypeError, ValueError):
                normalized_confidence = None
        confidence = normalized_confidence or 0.0
        five_tuple = _as_mapping(threat_data.get("five_tuple"))
        flow_metadata = _as_mapping(threat_data.get("flow_metadata"))
        token_info = _as_mapping(threat_data.get("token_info"))
        mapped_threats.append(
            {
                "threat_id": threat_data.get("id"),
                "title": primary_label,
                "severity": "high" if confidence >= 0.9 else "medium" if confidence >= 0.7 else "low",
                "confidence": normalized_confidence,
                "category": secondary_label or primary_label,
                "summary": secondary_label or "Edge-detected suspicious flow",
                "evidence": {
                    "five_tuple": five_tuple,
                    "flow_metadata": flow_metadata,
                    "traffic_tokens": token_info,
                    "edge_classification": dict(classification),
                },
            }
        )

    # Map incidents into report payload
    mapped_incidents = []
    for incident in incidents:
        incident_data = _as_mapping(incident)
        mapped_incidents.append(
            {
                "incident_id": incident_data.get("incident_id"),
                "headline": incident_data.get("headline"),
                "final_label": _normalize_label(incident_data.get("final_label")),
                "risk_level": incident_data.get("risk_level", "low"),
                "supporting_threat_count": _as_non_negative_int(
                    incident_data.get("supporting_threat_count"), fallback=0
                ),
                "supporting_threat_ids": list(incident_data.get("supporting_threat_ids") or []),
                "top_evidence_signals": list(incident_data.get("top_evidence_signals") or []),
                "primary_five_tuples": list(incident_data.get("primary_five_tuples") or []),
                "rationale": incident_data.get("rationale"),
            }
        )

    return {
        "edge_id": edge_id,
        "report_id": meta.get("task_id"),
        "source": "edge-agent",
        "reported_at": meta.get("timestamp"),
        "intel": {
            "schema_version": "edge-intel/v1",
            "summary": {
                "headline": headline,
                "risk_level": _derive_risk_level(threat_count),
                "threat_count": threat_count,
            },
            "incidents": mapped_incidents,
            "threats": mapped_threats,
            "statistics": statistics,
            "metrics": metrics,
            "context": {
                "analysis_constraints": {
                    "max_time_window_s": max_time_window,
                    "max_packet_count": max_packet_count,
                    "max_token_length": max_token_length,
                },
            },
        },
    }


def build_event_package(
    result: dict[str, Any],
    *,
    edge_id: str,
    event_id: str,
    flow_id: str,
    session_id: str,
    evidence_id: str,
    available_levels: list[str],
) -> dict[str, Any]:
    meta = _as_mapping(result.get("meta"))
    threat = _as_mapping((result.get("threats") or [{}])[0])
    classification = _as_mapping(threat.get("classification"))
    flow_metadata = _as_mapping(threat.get("flow_metadata"))
    token_info = _as_mapping(threat.get("token_info"))
    five_tuple = _as_mapping(threat.get("five_tuple"))
    edge_label = _normalize_label(classification.get("primary_label"))
    llm_label = _normalize_label(classification.get("secondary_label"), fallback=edge_label)
    edge_confidence = _as_float(classification.get("confidence"))
    normalized_available_levels = _normalize_available_levels(available_levels)
    primary_incident = _select_primary_incident(result.get("incidents"), flow_id)
    behavior_features = _as_mapping(primary_incident.get("behavior_features"))
    interval_distribution = _as_mapping(behavior_features.get("interval_distribution"))
    local_context = {
        "similar_event_count": _as_non_negative_int(primary_incident.get("supporting_threat_count"), fallback=1),
        "source_burst_score": _as_finite_float(behavior_features.get("source_burst_score")),
        "unique_source_port_count": _as_optional_non_negative_int(behavior_features.get("unique_source_port_count")),
        "is_behaviorally_periodic": _as_optional_bool(interval_distribution.get("is_periodic")),
        "interval_median_seconds": _as_finite_float(interval_distribution.get("median_seconds")),
        "refined_label": _normalize_label(primary_incident.get("final_label"), fallback=edge_label),
        "refined_confidence": _as_finite_float(primary_incident.get("refined_confidence")),
        "classification_reason": _as_non_empty_str(primary_incident.get("classification_reason")),
        "destination_burst_score": None,
        "is_first_seen": True,
        "impacted_host_count": 1,
        "recent_neighbor_events": [],
    }

    return {
        "edge_id": edge_id,
        "event_id": event_id,
        "flow_id": flow_id,
        "session_id": session_id,
        "source": "edge-agent",
        "reported_at": meta.get("timestamp"),
        "event": {
            "identity": {
                "event_id": event_id,
                "edge_id": edge_id,
                "flow_id": flow_id,
                "session_id": session_id,
            },
            "flow_summary": {
                **five_tuple,
                "packet_count": flow_metadata.get("packet_count"),
                "byte_count": flow_metadata.get("byte_count"),
            },
            "edge_assessment": {
                "edge_label": edge_label,
                "final_label": _normalize_label(
                    classification.get("final_label"),
                    fallback=edge_label,
                ),
                "llm_raw_label": _normalize_label(
                    classification.get("llm_raw_label"),
                    fallback=edge_label,
                ),
                "edge_confidence": edge_confidence,
                "svm_score": _as_float(threat.get("svm_score")),
                "llm_label": llm_label,
                "llm_confidence": _as_float(classification.get("llm_confidence")),
                "parse_status": _normalize_label(
                    classification.get("parse_status"),
                    fallback="unknown",
                ),
                "final_reason": _as_non_empty_str(classification.get("final_reason")),
                "guardrail_candidate": classification.get("guardrail_candidate") is True,
                "guardrail_adjusted": classification.get("guardrail_adjusted") is True,
                "evidence_signals": list(classification.get("evidence_signals") or []),
                "rule_hits": list(threat.get("rule_hits") or []),
                "feature_summary": _as_mapping(threat.get("feature_summary")),
                "model_versions": {
                    "edge_agent": meta.get("agent_version"),
                    "llm_model": classification.get("model"),
                },
            },
            "lightweight_evidence": {
                "key_tokens": list(token_info.get("top_tokens") or []),
                "protocol_anomalies": list(token_info.get("protocol_anomalies") or []),
                "behavior_summary": token_info.get("behavior_summary"),
                "sanitized_snippets": list(token_info.get("sanitized_snippets") or []),
                "statistical_features": flow_metadata,
            },
            "local_context": local_context,
            "retrieval_handle": {
                "evidence_id": evidence_id,
                "cache_ttl_seconds": 900,
                "available_levels": normalized_available_levels,
                "supports_correlated_flows": True,
                "supports_followup_tracking": True,
            },
        },
    }
