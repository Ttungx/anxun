"""
探微 (Tanwei) - Incident Aggregator

Compresses many per-flow threat rows into a smaller set of incident rows,
grouped by (final_label, dst_ip, dst_port).  Each incident retains a
traceable link to its supporting threats via ``supporting_threat_ids``.
"""

from __future__ import annotations

import hashlib
from typing import Any


def aggregate_incidents(threats: list[dict]) -> list[dict]:
    """Group related threats into incidents.

    Aggregation key: ``(final_label, dst_ip, dst_port)``.

    Each produced incident includes:
    - incident_id
    - headline
    - final_label
    - risk_level
    - supporting_threat_count
    - supporting_threat_ids   (traceability)
    - top_evidence_signals
    - primary_five_tuples
    - rationale

    Args:
        threats: List of threat dicts as produced by the edge detection
            pipeline.  Each must have at least ``id``, ``five_tuple``,
            and ``classification`` keys.

    Returns:
        A list of incident dicts, sorted by supporting_threat_count
        descending (most impactful incidents first).
    """
    buckets: dict[tuple[str, str, int], list[dict]] = {}

    for threat in threats:
        five_tuple = threat.get("five_tuple") or {}
        classification = threat.get("classification") or {}

        label = str(classification.get("final_label") or "Suspicious")
        dst_ip = str(five_tuple.get("dst_ip") or "")
        dst_port = int(five_tuple.get("dst_port") or 0)

        bucket_key = (label, dst_ip, dst_port)
        buckets.setdefault(bucket_key, []).append(threat)

    incidents: list[dict[str, Any]] = []
    for index, ((label, dst_ip, dst_port), grouped) in enumerate(
        sorted(buckets.items()), start=1
    ):
        # Collect unique evidence signals across all grouped threats
        all_signals: set[str] = set()
        for t in grouped:
            classification = t.get("classification") or {}
            for signal in classification.get("evidence_signals") or []:
                if signal.strip():
                    all_signals.add(signal.strip())

        # Primary five-tuples: up to 3 representative flows
        primary_five_tuples = []
        for t in grouped[:3]:
            ft = t.get("five_tuple") or {}
            if ft:
                primary_five_tuples.append(ft)

        # Derive risk level from label
        risk_level = _derive_risk_level(label, len(grouped))

        # Stable incident_id derived from bucket key for idempotency
        key_str = f"{label}:{dst_ip}:{dst_port}"
        short_hash = hashlib.md5(key_str.encode()).hexdigest()[:8]
        incident_id = f"incident-{short_hash}"

        incidents.append(
            {
                "incident_id": incident_id,
                "headline": f"{label} activity toward {dst_ip}:{dst_port}",
                "final_label": label,
                "risk_level": risk_level,
                "supporting_threat_count": len(grouped),
                "supporting_threat_ids": [t.get("id") for t in grouped],
                "top_evidence_signals": sorted(all_signals)[:5],
                "primary_five_tuples": primary_five_tuples,
                "rationale": (
                    f"{len(grouped)} related anomalous flows "
                    f"were grouped into one incident."
                ),
            }
        )

    # Sort: most impactful incidents first
    incidents.sort(key=lambda inc: inc["supporting_threat_count"], reverse=True)

    return incidents


def _derive_risk_level(label: str, count: int) -> str:
    """Derive risk level from label and supporting count."""
    high_labels = {"Exploit", "Malware", "C2"}
    if label in high_labels or count >= 5:
        return "high"
    if label in {"Suspicious", "Scan", "DDoS"} or count >= 2:
        return "medium"
    return "low"
