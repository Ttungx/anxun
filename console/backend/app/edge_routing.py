"""
Edge routing helper for console backend.

Resolves which edge agents should receive a detection request
based on the selected edge_id and broadcast settings.
"""

from typing import Dict, List, Tuple


def get_routable_edge_ids(edge_url_map: Dict[str, str]) -> List[str]:
    """Return edge IDs that are currently routable by the console backend."""
    return [
        edge_id
        for edge_id, edge_url in edge_url_map.items()
        if str(edge_id).strip() and str(edge_url).strip()
    ]


def resolve_edge_targets(
    *,
    selected_edge_id: str,
    broadcast_enabled: bool,
    broadcast_edge_ids: List[str],
    edge_url_map: Dict[str, str],
) -> List[Tuple[str, str]]:
    """Resolve target edge agents for a detection request.

    Args:
        selected_edge_id: The primary edge to target.
        broadcast_enabled: Whether broadcast mode is explicitly enabled.
        broadcast_edge_ids: List of edge IDs to broadcast to when enabled.
        edge_url_map: Mapping from edge_id to its internal URL.

    Returns:
        List of (edge_id, url) tuples for each target edge.

    Raises:
        ValueError: If selected_edge_id is not in edge_url_map.
    """
    if broadcast_enabled and broadcast_edge_ids:
        return [
            (edge_id, edge_url_map[edge_id])
            for edge_id in broadcast_edge_ids
            if edge_id in edge_url_map
        ]

    if selected_edge_id not in edge_url_map:
        raise ValueError(f"Unknown edge_id: {selected_edge_id}")

    return [(selected_edge_id, edge_url_map[selected_edge_id])]
