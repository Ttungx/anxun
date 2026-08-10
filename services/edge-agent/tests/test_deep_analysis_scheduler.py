from app.deep_analysis_scheduler import (
    DeepAnalysisScheduler,
    ScheduledWindow,
    normalize_boundary_recall,
)


def test_scheduler_respects_concurrency_limit():
    scheduler = DeepAnalysisScheduler(max_inflight=2)
    windows = [ScheduledWindow(window_id=f"w{i}", flow_key=("a", 1, "b", 2, "TCP")) for i in range(4)]

    for window in windows:
        scheduler.enqueue(window)

    started = scheduler.start_available()

    assert len(started) == 2
    assert scheduler.inflight_count == 2
    assert scheduler.queued_count == 2
    assert scheduler.conservation_holds()


def test_scheduler_merges_adjacent_windows_for_same_flow():
    scheduler = DeepAnalysisScheduler(max_inflight=1, merge_gap_seconds=0.5)
    first = ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.0, last_seen_at=1.5)
    second = ScheduledWindow(window_id="w2", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.6, last_seen_at=2.0)

    scheduler.enqueue(first)
    scheduler.enqueue(second)

    assert scheduler.queued_count == 1
    assert scheduler.submitted_count == 1
    assert scheduler.conservation_holds()


def test_scheduler_requires_promotion_for_low_confidence_window():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40))

    assert scheduler.queued_count == 0
    assert scheduler.pending_promotion_count == 1
    assert scheduler.has_work is True


def test_scheduler_only_pending_starts_when_capacity_available():
    """only-pending must enter analysis; previously start_available left them stranded
    when the main loop never checked pending, and drain was incomplete."""
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(
        ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40)
    )

    started = scheduler.start_available()

    assert len(started) == 1
    assert started[0].window_id == "w-low"
    assert scheduler.pending_promotion_count == 0
    assert scheduler.inflight_count == 1
    assert scheduler.conservation_holds()

    scheduler.mark_done("w-low")
    assert scheduler.analyzed_count == 1
    assert scheduler.has_work is False
    assert scheduler.conservation_holds()


def test_scheduler_mixed_queue_prefers_high_confidence_before_pending():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(
        ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40)
    )
    scheduler.enqueue(
        ScheduledWindow(window_id="w-high", flow_key=("c", 3, "d", 4, "TCP"), svm_confidence=0.95)
    )

    started = scheduler.start_available()

    assert len(started) == 1
    assert started[0].window_id == "w-high"
    # High-priority queue drained; pending is promoted into queue but not yet
    # started because inflight is full.
    assert scheduler.inflight_count == 1
    assert scheduler.queued_count == 1
    assert scheduler.pending_promotion_count == 0
    assert scheduler.conservation_holds()

    scheduler.mark_done("w-high")
    started2 = scheduler.start_available()
    assert len(started2) == 1
    assert started2[0].window_id == "w-low"
    scheduler.mark_done("w-low")
    assert scheduler.analyzed_count == 2
    assert scheduler.conservation_holds()


def test_scheduler_pending_promotion_applies_merge_semantics():
    scheduler = DeepAnalysisScheduler(max_inflight=2, merge_gap_seconds=0.5, promotion_confidence=0.85)
    first = ScheduledWindow(
        window_id="p1",
        flow_key=("a", 1, "b", 2, "TCP"),
        started_at=1.0,
        last_seen_at=1.5,
        packet_count=3,
        svm_confidence=0.40,
    )
    second = ScheduledWindow(
        window_id="p2",
        flow_key=("a", 1, "b", 2, "TCP"),
        started_at=1.6,
        last_seen_at=2.0,
        packet_count=2,
        svm_confidence=0.50,
    )
    scheduler.enqueue(first)
    scheduler.enqueue(second)
    assert scheduler.pending_promotion_count == 2
    assert scheduler.submitted_count == 2

    started = scheduler.start_available()

    assert len(started) == 1
    assert started[0].packet_count == 5
    assert scheduler.submitted_count == 1
    assert scheduler.conservation_holds()


def test_scheduler_exposes_snapshot_counts():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.95))
    scheduler.enqueue(ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40))
    scheduler.start_available()

    snap = scheduler.snapshot_counts()
    assert snap["queued"] == 1
    assert snap["inflight"] == 1
    assert snap["pending_promotion"] == 0
    assert snap["submitted"] == 2
    assert snap["analyzed"] == 0
    assert snap["failed"] == 0
    assert snap["queue_depth"] == 2
    assert scheduler.conservation_holds()


def test_scheduler_mark_done_failed_counts_toward_conservation():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.95))
    started = scheduler.start_available()
    assert len(started) == 1
    scheduler.mark_done("w1", failed=True)
    assert scheduler.failed_count == 1
    assert scheduler.analyzed_count == 0
    assert scheduler.conservation_holds()


def test_normalize_boundary_recall_never_invents_false():
    assert normalize_boundary_recall(True) == "true"
    assert normalize_boundary_recall(False) == "false"
    assert normalize_boundary_recall(None) == "unknown"
    assert normalize_boundary_recall("yes") == "unknown"
