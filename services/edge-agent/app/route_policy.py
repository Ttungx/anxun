from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = "tanwei-route-policy/v1"


@dataclass(frozen=True)
class RoutePolicy:
    policy_id: str
    revision: int
    max_queue: int | None = None
    promotion_confidence: float = 0.85


def _policy_payload(policy: RoutePolicy) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "policy_id": policy.policy_id,
        "revision": policy.revision,
        "max_queue": policy.max_queue,
        "promotion_confidence": policy.promotion_confidence,
    }


def policy_hash(policy: RoutePolicy) -> str:
    """sha256 of canonical JSON payload (sorted keys), no timestamps."""
    payload = _policy_payload(policy)
    s = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RouteDecision:
    disposition: str
    policy_id: str
    revision: int
    policy_hash: str
    reason: str


def default_route_policy() -> RoutePolicy:
    return RoutePolicy(
        policy_id="hard-cascade",
        revision=1,
        max_queue=None,
        promotion_confidence=0.85,
    )


def route(policy: RoutePolicy, *, queue_depth: int) -> RouteDecision:
    """Pure function. Window unused for v1 (carried only in future reason)."""
    if policy.max_queue is not None and queue_depth >= policy.max_queue:
        disposition = "expire"
        reason = f"queue_depth_exceeded (max_queue={policy.max_queue})"
    else:
        disposition = "enqueue"
        reason = "hard_cascade_default"
    return RouteDecision(
        disposition=disposition,
        policy_id=policy.policy_id,
        revision=policy.revision,
        policy_hash=policy_hash(policy),
        reason=reason,
    )
