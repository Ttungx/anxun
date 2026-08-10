from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


FlowKey = Tuple[str, int, str, int, str]


@dataclass
class PacketEnvelope:
    timestamp: float
    tcp_flags: set[str]
    payload_preview: str
    size: int = 0


@dataclass
class SuspiciousWindow:
    window_id: str
    flow_key: FlowKey
    started_at: float
    last_seen_at: float
    packet_count: int = 0
    byte_count: int = 0
    payload_preview: List[str] = field(default_factory=list)
    close_reason: Optional[str] = None
    svm_confidence: float = 1.0
    # "true" | "false" | "unknown" — never invent false when SVM omitted the field.
    boundary_recall: str = "unknown"


class SuspiciousWindowManager:
    def __init__(
        self,
        packet_limit: int,
        time_limit_seconds: float,
        idle_timeout_seconds: float,
        observation_policy: Any | None = None,
    ):
        self.packet_limit = packet_limit
        self.time_limit_seconds = time_limit_seconds
        self.idle_timeout_seconds = idle_timeout_seconds
        self.observation_policy = observation_policy
        self._active: Dict[FlowKey, SuspiciousWindow] = {}

    def active_window_count(self, flow_key: FlowKey) -> int:
        return 1 if flow_key in self._active else 0

    def snapshot_counts(self) -> dict[str, int]:
        return {
            "active_windows": len(self._active),
        }

    def ingest(
        self,
        *,
        flow_key: FlowKey,
        packet: PacketEnvelope,
        svm_confidence: float = 1.0,
        boundary_recall: str = "unknown",
    ) -> List[SuspiciousWindow]:
        window = self._active.get(flow_key)
        if window is None:
            window = SuspiciousWindow(
                window_id=str(uuid.uuid4()),
                flow_key=flow_key,
                started_at=packet.timestamp,
                last_seen_at=packet.timestamp,
                svm_confidence=svm_confidence,
                boundary_recall=boundary_recall,
            )
            self._active[flow_key] = window

        window.packet_count += 1
        window.byte_count += packet.size
        window.last_seen_at = packet.timestamp
        if packet.payload_preview:
            window.payload_preview.append(packet.payload_preview)
        window.svm_confidence = max(window.svm_confidence, svm_confidence)
        window.boundary_recall = _merge_boundary_recall(window.boundary_recall, boundary_recall)

        if "FIN" in packet.tcp_flags or "RST" in packet.tcp_flags:
            return [self._close(flow_key, "flow_closed")]
        limits = self._effective_limits(flow_key)

        if window.packet_count >= limits["packet_limit"]:
            return [self._close(flow_key, "packet_limit")]
        if (window.last_seen_at - window.started_at) >= limits["time_limit_seconds"]:
            return [self._close(flow_key, "time_limit")]
        return []

    def flush_idle(self, *, now: float) -> List[SuspiciousWindow]:
        closed: List[SuspiciousWindow] = []
        for flow_key, window in list(self._active.items()):
            limits = self._effective_limits(flow_key)
            if (now - window.last_seen_at) >= limits["idle_timeout_seconds"]:
                closed.append(self._close(flow_key, "idle_timeout"))
        return closed

    def close_flow(self, flow_key: FlowKey, reason: str = "flow_closed") -> Optional[SuspiciousWindow]:
        if flow_key not in self._active:
            return None
        return self._close(flow_key, reason)

    def _close(self, flow_key: FlowKey, reason: str) -> SuspiciousWindow:
        window = self._active.pop(flow_key)
        window.close_reason = reason
        return window

    def _effective_limits(self, flow_key: FlowKey) -> dict[str, float | int]:
        if self.observation_policy is None:
            return {
                "packet_limit": self.packet_limit,
                "time_limit_seconds": self.time_limit_seconds,
                "idle_timeout_seconds": self.idle_timeout_seconds,
            }
        return self.observation_policy.effective_window_limits(
            flow_key,
            packet_limit=self.packet_limit,
            time_limit_seconds=self.time_limit_seconds,
            idle_timeout_seconds=self.idle_timeout_seconds,
        )


def _merge_boundary_recall(left: str, right: str) -> str:
    if left == "true" or right == "true":
        return "true"
    if left == "false" and right == "false":
        return "false"
    return "unknown"
