from app.deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow


def test_scheduler_respects_concurrency_limit():
    scheduler = DeepAnalysisScheduler(max_inflight=2)
    windows = [ScheduledWindow(window_id=f"w{i}", flow_key=("a", 1, "b", 2, "TCP")) for i in range(4)]

    for window in windows:
        scheduler.enqueue(window)

    started = scheduler.start_available()

    assert len(started) == 2
    assert scheduler.inflight_count == 2
    assert scheduler.queued_count == 2


def test_scheduler_merges_adjacent_windows_for_same_flow():
    scheduler = DeepAnalysisScheduler(max_inflight=1, merge_gap_seconds=0.5)
    first = ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.0, last_seen_at=1.5)
    second = ScheduledWindow(window_id="w2", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.6, last_seen_at=2.0)

    scheduler.enqueue(first)
    scheduler.enqueue(second)

    assert scheduler.queued_count == 1


def test_scheduler_requires_promotion_for_low_confidence_window():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40))

    assert scheduler.queued_count == 0
    assert scheduler.pending_promotion_count == 1


def test_scheduler_exposes_snapshot_counts():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.95))
    scheduler.enqueue(ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40))
    scheduler.start_available()

    assert scheduler.snapshot_counts() == {
        "queued": 0,
        "inflight": 1,
        "pending_promotion": 1,
    }
