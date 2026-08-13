from __future__ import annotations

from typing import Any


def build_fusion_snapshot(task: Any, *, threats: list[Any], incidents: list[Any]) -> dict[str, Any]:
    """Internal admission snapshot. Never a Central verdict."""
    return {
        "schema_version": "tanwei-fusion-snapshot/v1",
        "decision_effect": "shadow_only",
        "admission_eligible": False,
        "threat_count": len(threats or []),
        "incident_count": len(incidents or []),
        "behavior_shadow_count": len(getattr(task, "behavior_shadow_records", None) or []),
        "seqcls_shadow_count": len(getattr(task, "seqcls_shadow_records", None) or []),
        "route_policy_id": "hard-cascade",
    }
