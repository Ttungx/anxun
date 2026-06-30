"""
探微 (Tanwei) - Incident Aggregator

Compresses many per-flow threat rows into a smaller set of incident rows,
grouped by (final_label, dst_ip, dst_port).  Each incident retains a
traceable link to its supporting threats via ``supporting_threat_ids``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from app.behavior_classifier import classify_behavior
from app.behavior_features import extract_behavior_features


def aggregate_incidents(threats: list[dict]) -> list[dict]:
    """Group related threats into incidents.

    Aggregation key: base ``(final_label, dst_ip, dst_port)``.

    Each produced incident includes:
    - incident_id
    - headline
    - final_label
    - risk_level
    - supporting_threat_count
    - supporting_threat_ids   (traceability)
    - top_evidence_signals
    - primary_five_tuples
    - base_label
    - refined_confidence
    - classification_reason
    - behavior_features
    - rationale

    Args:
        threats: List of threat mappings as produced by the edge detection
            pipeline. Malformed items and malformed nested ``five_tuple`` or
            ``classification`` values are normalized to empty mappings.

    Returns:
        A list of incident dicts, sorted by supporting_threat_count
        descending (most impactful incidents first).
    """
    buckets: dict[tuple[str, str, int], list[dict]] = {}

    for threat in threats:
        threat_data = _as_mapping(threat)
        five_tuple = _as_mapping(threat_data.get("five_tuple"))
        classification = _as_mapping(threat_data.get("classification"))

        label = str(classification.get("final_label") or "Suspicious")
        dst_ip = str(five_tuple.get("dst_ip") or "")
        dst_port = _coerce_port(five_tuple.get("dst_port"))

        normalized_threat = dict(threat_data)
        normalized_threat["five_tuple"] = five_tuple
        normalized_threat["classification"] = classification

        bucket_key = (label, dst_ip, dst_port)
        buckets.setdefault(bucket_key, []).append(normalized_threat)

    incidents: list[dict[str, Any]] = []
    for (label, dst_ip, dst_port), grouped in sorted(buckets.items()):
        behavior_features = extract_behavior_features(grouped)
        behavior_classification = classify_behavior(behavior_features, base_label=label)
        final_label = str(behavior_classification.get("refined_label") or label)
        refined_confidence = behavior_classification.get("refined_confidence")
        classification_reason = str(
            behavior_classification.get("classification_reason")
            or "behavior_rule: no_refinement"
        )

        # Collect unique evidence signals across all grouped threats
        all_signals: set[str] = set()
        for t in grouped:
            classification = t.get("classification") or {}
            for signal in classification.get("evidence_signals") or []:
                signal_text = str(signal).strip()
                if signal_text:
                    all_signals.add(signal_text)

        # Primary five-tuples: up to 3 representative flows
        primary_five_tuples = []
        for t in grouped[:3]:
            ft = t.get("five_tuple") or {}
            if ft:
                primary_five_tuples.append(ft)

        # Derive risk level from refined label
        risk_level = _derive_risk_level(final_label, len(grouped))

        # Stable incident_id derived from bucket key for idempotency
        key_str = f"{label}:{final_label}:{dst_ip}:{dst_port}"
        short_hash = hashlib.md5(key_str.encode()).hexdigest()[:8]
        incident_id = f"incident-{short_hash}"

        incidents.append(
            {
                "incident_id": incident_id,
                "headline": f"{final_label} activity toward {dst_ip}:{dst_port}",
                "base_label": label,
                "final_label": final_label,
                "risk_level": risk_level,
                "supporting_threat_count": len(grouped),
                "supporting_threat_ids": [t.get("id") for t in grouped],
                "top_evidence_signals": sorted(all_signals)[:5],
                "primary_five_tuples": primary_five_tuples,
                "refined_confidence": refined_confidence,
                "classification_reason": classification_reason,
                "behavior_features": behavior_features,
                "rationale": (
                    f"{len(grouped)} related {final_label} flows "
                    f"were grouped into one incident."
                ),
            }
        )

    # Sort: most impactful incidents first
    incidents.sort(key=lambda inc: inc["supporting_threat_count"], reverse=True)

    return incidents


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _coerce_port(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _derive_risk_level(label: str, count: int) -> str:
    """Derive risk level from label and supporting count."""
    high_labels = {"Exploit", "Malware", "C2"}
    if label in high_labels or count >= 5:
        return "high"
    if label in {"Suspicious", "Scan", "DDoS"} or count >= 2:
        return "medium"
    return "low"
