from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Tuple


FlowKey = Tuple[str, int, str, int, str]


@dataclass
class ScheduledWindow:
    window_id: str
    flow_key: FlowKey
    started_at: float = 0.0
    last_seen_at: float = 0.0
    packet_count: int = 0
    byte_count: int = 0
    close_reason: str | None = None
    svm_confidence: float = 1.0
    payload_preview: List[str] = field(default_factory=list)


class DeepAnalysisScheduler:
    def __init__(
        self,
        max_inflight: int,
        merge_gap_seconds: float = 0.5,
        promotion_confidence: float = 0.85,
        observation_policy: Any | None = None,
    ):
        self.max_inflight = max_inflight
        self.merge_gap_seconds = merge_gap_seconds
        self.promotion_confidence = promotion_confidence
        self.observation_policy = observation_policy
        self._queue: List[ScheduledWindow] = []
        self._inflight: List[ScheduledWindow] = []
        self._pending_promotion: List[ScheduledWindow] = []

    @property
    def queued_count(self) -> int:
        return len(self._queue)

    @property
    def inflight_count(self) -> int:
        return len(self._inflight)

    @property
    def pending_promotion_count(self) -> int:
        return len(self._pending_promotion)

    def snapshot_counts(self) -> dict[str, int]:
        return {
            "queued": self.queued_count,
            "inflight": self.inflight_count,
            "pending_promotion": self.pending_promotion_count,
        }

    def enqueue(self, window: ScheduledWindow) -> None:
        limits = self._effective_limits(window.flow_key)
        if window.svm_confidence < limits["promotion_confidence"]:
            self._pending_promotion.append(window)
            return

        if self._queue:
            last = self._queue[-1]
            gap_seconds = window.started_at - last.last_seen_at
            if (
                last.flow_key == window.flow_key
                and window.started_at > 0
                and last.last_seen_at > 0
                and gap_seconds >= 0
                and gap_seconds <= self.merge_gap_seconds
            ):
                last.last_seen_at = max(last.last_seen_at, window.last_seen_at)
                last.packet_count += window.packet_count
                last.byte_count += window.byte_count
                last.payload_preview.extend(window.payload_preview)
                last.svm_confidence = max(last.svm_confidence, window.svm_confidence)
                return

        self._queue.append(window)

    def start_available(self) -> List[ScheduledWindow]:
        started: List[ScheduledWindow] = []
        while self._queue:
            window = self._queue[0]
            limits = self._effective_limits(window.flow_key)
            if len(self._inflight) >= limits["max_inflight"]:
                break
            window = self._queue.pop(0)
            self._inflight.append(window)
            started.append(window)

        # Drain pending_promotion into the main queue when there is spare
        # capacity.  Previously these low-confidence windows were enqueued
        # into ``_pending_promotion`` but never consumed, causing silent
        # window loss.  They are still analysed — just at lower priority.
        if self._pending_promotion and len(self._inflight) < self.max_inflight:
            spare = self.max_inflight - len(self._inflight)
            promoted = self._pending_promotion[:spare]
            self._pending_promotion = self._pending_promotion[spare:]
            for window in promoted:
                self._inflight.append(window)
                started.append(window)

        return started

    def _effective_limits(self, flow_key: FlowKey) -> dict[str, int | float]:
        if self.observation_policy is None:
            return {
                "max_inflight": self.max_inflight,
                "promotion_confidence": self.promotion_confidence,
            }
        return self.observation_policy.effective_scheduler_limits(
            flow_key,
            max_inflight=self.max_inflight,
            promotion_confidence=self.promotion_confidence,
        )

    def mark_done(self, window_id: str) -> None:
        self._inflight = [item for item in self._inflight if item.window_id != window_id]
