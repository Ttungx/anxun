from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable


FlowKey = tuple[str, int, str, int, str]
SUPPORTED_ACTION_TYPES = {
    "increase_observation",
    "track_entity",
    "extend_window",
    "raise_priority",
}


@dataclass(frozen=True)
class ObservationRule:
    action_type: str
    case_id: str | None
    event_id: str | None
    entity: Any
    expires_at: float


class ObservationPolicy:
    def __init__(
        self,
        *,
        default_ttl_seconds: int = 900,
        time_source: Callable[[], float] | None = None,
    ) -> None:
        self.default_ttl_seconds = max(int(default_ttl_seconds), 1)
        self._time_source = time_source or time.time
        self._rules: list[ObservationRule] = []
        self._lock = Lock()

    def clear(self) -> None:
        with self._lock:
            self._rules.clear()

    def apply_action(self, request: dict[str, Any]) -> dict[str, Any]:
        action_type = str(request.get("action_type") or "").strip()
        if action_type not in SUPPORTED_ACTION_TYPES:
            raise ValueError(f"Unsupported action `{action_type}`.")

        ttl_seconds = self._coerce_ttl(request.get("tracking_ttl_seconds"))
        entity = request.get("entity") or request.get("target") or request.get("five_tuple")
        if isinstance(entity, dict):
            for port_key in ("src_port", "dst_port"):
                raw = entity.get(port_key)
                if raw is not None:
                    try:
                        int(raw)
                    except (TypeError, ValueError):
                        raise ValueError(
                            f"entity.{port_key} must be an integer or numeric string, got: {raw!r}"
                        )
        now = self._time_source()
        expires_at = now + ttl_seconds
        rule = ObservationRule(
            action_type=action_type,
            case_id=self._optional_text(request.get("case_id")),
            event_id=self._optional_text(request.get("event_id")),
            entity=entity,
            expires_at=expires_at,
        )
        with self._lock:
            self._evict_expired_locked(now)
            self._rules.append(rule)

        response = {
            "status": "accepted",
            "action_type": action_type,
            "case_id": request.get("case_id"),
            "event_id": request.get("event_id"),
            "tracking_ttl_seconds": ttl_seconds,
            "expires_at": expires_at,
        }
        if entity is not None:
            response["tracked_entity"] = entity
        return response

    def should_track_flow(self, flow_key: FlowKey) -> bool:
        return any(self._matching_rules(flow_key))

    def effective_flow_limits(
        self,
        flow_key: FlowKey,
        *,
        max_packet_count: int,
        max_time_window: int,
    ) -> dict[str, int]:
        multiplier = 2 if self._has_matching_action(flow_key, {"increase_observation"}) else 1
        return {
            "max_packet_count": int(max_packet_count) * multiplier,
            "max_time_window": int(max_time_window) * multiplier,
        }

    def effective_window_limits(
        self,
        flow_key: FlowKey,
        *,
        packet_limit: int,
        time_limit_seconds: float,
        idle_timeout_seconds: float,
    ) -> dict[str, float | int]:
        multiplier = 2 if self._has_matching_action(flow_key, {"increase_observation", "extend_window"}) else 1
        return {
            "packet_limit": int(packet_limit) * multiplier,
            "time_limit_seconds": float(time_limit_seconds) * multiplier,
            "idle_timeout_seconds": float(idle_timeout_seconds) * multiplier,
        }

    def effective_scheduler_limits(
        self,
        flow_key: FlowKey,
        *,
        max_inflight: int,
        promotion_confidence: float,
    ) -> dict[str, int | float]:
        if self._has_matching_action(flow_key, {"increase_observation", "track_entity", "raise_priority"}):
            return {
                "max_inflight": int(max_inflight) + 1,
                "promotion_confidence": min(float(promotion_confidence), 0.5),
            }
        return {
            "max_inflight": int(max_inflight),
            "promotion_confidence": float(promotion_confidence),
        }

    def _has_matching_action(self, flow_key: FlowKey, action_types: set[str]) -> bool:
        return any(rule.action_type in action_types for rule in self._matching_rules(flow_key))

    def _matching_rules(self, flow_key: FlowKey) -> list[ObservationRule]:
        now = self._time_source()
        with self._lock:
            self._evict_expired_locked(now)
            return [rule for rule in self._rules if self._matches_entity(rule.entity, flow_key)]

    def _matches_entity(self, entity: Any, flow_key: FlowKey) -> bool:
        if entity is None:
            return True
        src_ip, src_port, dst_ip, dst_port, protocol = flow_key
        if isinstance(entity, str):
            return entity in {src_ip, dst_ip, str(src_port), str(dst_port), protocol}
        if isinstance(entity, dict):
            for key in ("ip", "src_ip", "dst_ip"):
                value = entity.get(key)
                if value is not None and str(value) in {src_ip, dst_ip}:
                    return True
            for port_key, actual_port in (("src_port", src_port), ("dst_port", dst_port)):
                raw = entity.get(port_key)
                if raw is None:
                    continue
                try:
                    if int(raw) != actual_port:
                        return False
                except (TypeError, ValueError):
                    # Malformed port spec (e.g. "abc") never matches and must
                    # not crash the detection pipeline.
                    return False
            if entity.get("protocol") is not None and str(entity["protocol"]) != protocol:
                return False
            keys = {"src_port", "dst_port", "protocol"}.intersection(entity)
            return bool(keys)
        return False

    def _evict_expired_locked(self, now: float) -> None:
        self._rules = [rule for rule in self._rules if rule.expires_at > now]

    def _coerce_ttl(self, value: Any) -> int:
        if value is None:
            return self.default_ttl_seconds
        return max(int(value), 1)

    def _optional_text(self, value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None
