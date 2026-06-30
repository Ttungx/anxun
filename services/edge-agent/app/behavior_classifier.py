"""Deterministic behavior refinement rules for edge-side classifications."""

import math
from typing import Any


NO_REFINEMENT_CONFIDENCE = 0.5
C2_BEACON_CONFIDENCE = 0.86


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
        or total_byte_count is None
        or not isinstance(interval_distribution, dict)
        or interval_distribution.get("is_periodic") is not True
    ):
        return default

    if (
        flow_count >= 3
        and source_burst_score <= 1.0
        and total_packet_count <= flow_count * 10
        and total_byte_count <= flow_count * 2048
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
