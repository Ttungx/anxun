"""Deterministic behavior refinement rules for edge-side classifications."""

import math
from typing import Any


NO_REFINEMENT_CONFIDENCE = 0.5
C2_BEACON_CONFIDENCE = 0.86
SCAN_CONFIDENCE = 0.82
C2_MIN_FLOW_COUNT = 3
C2_MAX_SOURCE_BURST_SCORE = 1.0
C2_MAX_PACKETS_PER_FLOW = 10
C2_MAX_BYTES_PER_FLOW = 2048
SCAN_MIN_FLOW_COUNT = 5
SCAN_MIN_SOURCE_BURST_SCORE = 0.8
SCAN_MAX_MEDIAN_SECONDS = 2.0
SCAN_MIN_CV = 0.5


def classify_behavior(features: dict[str, Any], base_label: str = "Suspicious") -> dict[str, Any]:
    default = {
        "refined_label": base_label,
        "refined_confidence": NO_REFINEMENT_CONFIDENCE,
        "classification_reason": "behavior_rule: no_refinement",
    }

    if base_label != "Suspicious" or not isinstance(features, dict):
        return default

    flow_count = _coerce_number(features.get("flow_count"))
    source_burst_score = _coerce_number(features.get("source_burst_score"))
    total_packet_count = _coerce_number(features.get("total_packet_count"))
    total_byte_count = _coerce_number(features.get("total_byte_count"))
    interval_distribution = features.get("interval_distribution")

    if (
        flow_count is None
        or source_burst_score is None
        or total_packet_count is None
        or not isinstance(interval_distribution, dict)
    ):
        return default

    if (
        flow_count < 0
        or source_burst_score < 0
        or total_packet_count < 0
        or (total_byte_count is not None and total_byte_count < 0)
    ):
        return default

    is_periodic = interval_distribution.get("is_periodic")
    if not isinstance(is_periodic, bool):
        return default

    if (
        is_periodic is True
        and total_byte_count is not None
        and flow_count >= C2_MIN_FLOW_COUNT
        and source_burst_score <= C2_MAX_SOURCE_BURST_SCORE
        and total_packet_count <= flow_count * C2_MAX_PACKETS_PER_FLOW
        and total_byte_count <= flow_count * C2_MAX_BYTES_PER_FLOW
    ):
        return {
            "refined_label": "C2",
            "refined_confidence": C2_BEACON_CONFIDENCE,
            "classification_reason": (
                "behavior_rule: c2_beacon periodic "
                f"flow_count={_format_number(flow_count)} "
                f"source_burst_score={source_burst_score} "
                f"total_packet_count={_format_number(total_packet_count)} "
                f"total_byte_count={_format_number(total_byte_count)}"
            ),
        }

    median_seconds = _coerce_number(interval_distribution.get("median_seconds"))
    cv = _coerce_number(interval_distribution.get("cv"))

    if median_seconds is None or cv is None or median_seconds < 0 or cv < 0:
        return default

    if (
        flow_count >= SCAN_MIN_FLOW_COUNT
        and source_burst_score >= SCAN_MIN_SOURCE_BURST_SCORE
        and median_seconds <= SCAN_MAX_MEDIAN_SECONDS
        and (is_periodic is False or cv >= SCAN_MIN_CV)
        and total_packet_count >= flow_count
    ):
        return {
            "refined_label": "Scan",
            "refined_confidence": SCAN_CONFIDENCE,
            "classification_reason": (
                "behavior_rule: scan_burst "
                f"flow_count={_format_number(flow_count)} "
                f"source_burst_score={source_burst_score} "
                f"median_seconds={median_seconds} "
                f"cv={cv}"
            ),
        }

    return default


def _coerce_number(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _format_number(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return str(value)
