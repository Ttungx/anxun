from __future__ import annotations

import logging
from collections import OrderedDict
from typing import Any


logger = logging.getLogger("central-agent.cross-edge-correlator")


def _normalized_non_empty_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    normalized = value.strip()
    if not normalized:
        return None

    return normalized


def find_cross_edge_groups(events: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    grouped_events: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    grouped_edges: dict[str, set[str]] = {}

    for candidate in events:
        if not isinstance(candidate, dict):
            continue

        event_payload = candidate.get("event")
        if not isinstance(event_payload, dict):
            continue

        flow_summary = event_payload.get("flow_summary")
        if not isinstance(flow_summary, dict):
            continue

        dst_ip = _normalized_non_empty_string(flow_summary.get("dst_ip"))
        edge_id = _normalized_non_empty_string(candidate.get("edge_id"))
        if dst_ip is None or edge_id is None:
            continue

        if dst_ip not in grouped_events:
            grouped_events[dst_ip] = []
            grouped_edges[dst_ip] = set()

        grouped_events[dst_ip].append(candidate)
        grouped_edges[dst_ip].add(edge_id)

    return [
        (dst_ip, grouped_events[dst_ip])
        for dst_ip in grouped_events
        if len(grouped_edges[dst_ip]) >= 2
    ]


def correlate_cross_edge(store: Any, hours: int = 24) -> dict[str, Any]:
    events = store.list_recent_events(hours=hours)
    groups = find_cross_edge_groups(events)

    merged_count = 0
    correlation_keys: list[str] = []

    for dst_ip, group_events in groups:
        distinct_case_ids: list[str] = []
        seen_case_ids: set[str] = set()
        for event in group_events:
            case_id = _normalized_non_empty_string(event.get("case_id"))
            if case_id is None or case_id in seen_case_ids:
                continue
            seen_case_ids.add(case_id)
            distinct_case_ids.append(case_id)

        if len(distinct_case_ids) < 2:
            continue

        target_case_id = distinct_case_ids[0]
        correlation_keys.append(dst_ip)

        for source_case_id in distinct_case_ids[1:]:
            try:
                merged_count += store.merge_case_into(
                    source_case_id=source_case_id,
                    target_case_id=target_case_id,
                )
            except Exception:
                logger.exception(
                    "Failed to merge cross-edge case %s into %s for dst_ip %s",
                    source_case_id,
                    target_case_id,
                    dst_ip,
                )

    return {"merged_count": merged_count, "correlation_keys": correlation_keys}
