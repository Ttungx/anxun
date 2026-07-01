"""Behavior feature extraction for suspicious edge flows."""

import statistics
import math
from datetime import datetime
from typing import Any


def extract_behavior_features(threats: list[dict]) -> dict[str, Any]:
    flow_count = len(threats)
    unique_source_ports = set()
    total_byte_count = 0
    total_packet_count = 0

    for threat in threats:
        five_tuple = threat.get("five_tuple")
        if isinstance(five_tuple, dict):
            src_port = _coerce_int(five_tuple.get("src_port"))
            if src_port is not None:
                unique_source_ports.add(src_port)

        flow_metadata = threat.get("flow_metadata")
        if not isinstance(flow_metadata, dict):
            continue
        total_byte_count += _non_negative_number(flow_metadata.get("byte_count"))
        total_packet_count += _non_negative_number(flow_metadata.get("packet_count"))

    unique_source_port_count = len(unique_source_ports)

    return {
        "flow_count": flow_count,
        "unique_source_port_count": unique_source_port_count,
        "total_byte_count": total_byte_count,
        "total_packet_count": total_packet_count,
        "source_burst_score": (
            0.0 if flow_count <= 0 else round(unique_source_port_count / flow_count, 3)
        ),
        "interval_distribution": _compute_interval_distribution(threats),
    }


def _coerce_int(value) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or not number.is_integer():
        return None
    return int(number)


def _non_negative_number(value):
    if value is None or isinstance(value, bool):
        return 0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(number) or number < 0:
        return 0
    return int(number) if number.is_integer() else number


def _parse_iso(ts) -> float | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts).timestamp()
    except (TypeError, ValueError):
        return None


def _compute_interval_distribution(threats) -> dict | None:
    times = []
    for threat in threats:
        flow_metadata = threat.get("flow_metadata")
        if not isinstance(flow_metadata, dict):
            flow_metadata = {}
        start_time = flow_metadata.get("start_time")
        timestamp = _parse_iso(start_time)
        if timestamp is not None:
            times.append(timestamp)

    times.sort()
    if len(times) < 2:
        return None

    intervals = [next_time - current_time for current_time, next_time in zip(times, times[1:])]
    mean = statistics.mean(intervals)
    median = statistics.median(intervals)
    cv = statistics.pstdev(intervals) / mean if mean > 0 else 1.0
    reported_cv = round(cv, 3)

    return {
        "intervals_seconds": [round(interval, 3) for interval in intervals],
        "median_seconds": round(median, 3),
        "mean_seconds": round(mean, 3),
        "cv": reported_cv,
        "is_periodic": reported_cv < 0.2,
    }
