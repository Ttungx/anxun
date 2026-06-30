"""Behavior feature extraction for suspicious edge flows."""

import statistics
from datetime import datetime
from typing import Any


def extract_behavior_features(threats: list[dict]) -> dict[str, Any]:
    return {
        "flow_count": len(threats),
        "interval_distribution": _compute_interval_distribution(threats),
    }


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
