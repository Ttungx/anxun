from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Tuple


FlowKey = Tuple[str, int, str, int, str]

# Provenance for SVM boundary-recall: never invent False when the field is absent.
BoundaryRecallProvenance = str  # "true" | "false" | "unknown"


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
    boundary_recall: BoundaryRecallProvenance = "unknown"


class DeepAnalysisScheduler:
    """Priority queue for deep-analysis windows.

    High-confidence windows enter ``_queue`` immediately. Low-confidence
    windows wait in ``_pending_promotion`` and are only drained after the
    high-priority queue is empty. Draining reuses the same merge/dedup path
    used by normal enqueue so pending windows do not bypass adjacency merge.

    Conservation invariant (FND-01):

        submitted == queued + inflight + pending + analyzed + failed
    """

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
        self._submitted = 0
        self._analyzed = 0
        self._failed = 0
        self._merged = 0

    @property
    def queued_count(self) -> int:
        return len(self._queue)

    @property
    def inflight_count(self) -> int:
        return len(self._inflight)

    @property
    def pending_promotion_count(self) -> int:
        return len(self._pending_promotion)

    @property
    def submitted_count(self) -> int:
        return self._submitted

    @property
    def analyzed_count(self) -> int:
        return self._analyzed

    @property
    def failed_count(self) -> int:
        return self._failed

    @property
    def has_work(self) -> bool:
        """True while any window is still queued, inflight, or pending."""
        return bool(self._queue or self._inflight or self._pending_promotion)

    @property
    def queue_depth(self) -> int:
        """Observable depth used by progress/logging; includes pending."""
        return self.queued_count + self.inflight_count + self.pending_promotion_count

    def snapshot_counts(self) -> dict[str, int]:
        return {
            "queued": self.queued_count,
            "inflight": self.inflight_count,
            "pending_promotion": self.pending_promotion_count,
            "submitted": self._submitted,
            "analyzed": self._analyzed,
            "failed": self._failed,
            "merged": self._merged,
            "queue_depth": self.queue_depth,
        }

    def conservation_snapshot(self) -> dict[str, int]:
        """Mechanical conservation ledger for FND-01 assertions."""
        return {
            "submitted": self._submitted,
            "queued": self.queued_count,
            "inflight": self.inflight_count,
            "pending": self.pending_promotion_count,
            "analyzed": self._analyzed,
            "failed": self._failed,
        }

    def conservation_holds(self) -> bool:
        snap = self.conservation_snapshot()
        return snap["submitted"] == (
            snap["queued"]
            + snap["inflight"]
            + snap["pending"]
            + snap["analyzed"]
            + snap["failed"]
        )

    def enqueue(self, window: ScheduledWindow) -> None:
        limits = self._effective_limits(window.flow_key)
        if window.svm_confidence < limits["promotion_confidence"]:
            self._pending_promotion.append(window)
            self._submitted += 1
            return

        if self._try_merge_into_queue(window):
            return

        self._queue.append(window)
        self._submitted += 1

    def start_available(self) -> List[ScheduledWindow]:
        started: List[ScheduledWindow] = []
        started.extend(self._start_from_queue())

        # Lower-priority pending windows only enter the queue after the
        # high-priority queue has been drained. They still pass through the
        # same merge path before becoming inflight.
        if not self._queue and self._pending_promotion:
            self._promote_pending_into_queue()
            started.extend(self._start_from_queue())

        return started

    def mark_done(self, window_id: str, *, failed: bool = False) -> None:
        before = self.inflight_count
        self._inflight = [item for item in self._inflight if item.window_id != window_id]
        if self.inflight_count == before:
            return
        if failed:
            self._failed += 1
        else:
            self._analyzed += 1

    def _start_from_queue(self) -> List[ScheduledWindow]:
        started: List[ScheduledWindow] = []
        while self._queue:
            window = self._queue[0]
            limits = self._effective_limits(window.flow_key)
            if len(self._inflight) >= limits["max_inflight"]:
                break
            window = self._queue.pop(0)
            self._inflight.append(window)
            started.append(window)
        return started

    def _promote_pending_into_queue(self) -> None:
        pending = self._pending_promotion
        self._pending_promotion = []
        for window in pending:
            # Already counted in submitted when first enqueued as pending.
            if self._try_merge_into_queue(window):
                # Merged into an existing queued unit: one submitted slot is gone.
                self._submitted = max(0, self._submitted - 1)
                continue
            self._queue.append(window)

    def _try_merge_into_queue(self, window: ScheduledWindow) -> bool:
        if not self._queue:
            return False
        last = self._queue[-1]
        gap_seconds = window.started_at - last.last_seen_at
        if not (
            last.flow_key == window.flow_key
            and window.started_at > 0
            and last.last_seen_at > 0
            and gap_seconds >= 0
            and gap_seconds <= self.merge_gap_seconds
        ):
            return False
        last.last_seen_at = max(last.last_seen_at, window.last_seen_at)
        last.packet_count += window.packet_count
        last.byte_count += window.byte_count
        last.payload_preview.extend(window.payload_preview)
        last.svm_confidence = max(last.svm_confidence, window.svm_confidence)
        last.boundary_recall = _merge_boundary_recall(last.boundary_recall, window.boundary_recall)
        self._merged += 1
        return True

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


def normalize_boundary_recall(value: Any) -> BoundaryRecallProvenance:
    """Map SVM response field to explicit provenance without inventing False."""
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "unknown"


def _merge_boundary_recall(
    left: BoundaryRecallProvenance,
    right: BoundaryRecallProvenance,
) -> BoundaryRecallProvenance:
    if left == "true" or right == "true":
        return "true"
    if left == "false" and right == "false":
        return "false"
    if left == "false" or right == "false":
        # One side known false, other unknown → incomplete/unknown.
        if left == "unknown" or right == "unknown":
            return "unknown"
        return "false"
    return "unknown"
