from app.deep_analysis_progress import build_deep_analysis_snapshot
from app.deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow


def test_build_deep_analysis_snapshot_includes_completed_and_queue_counters():
    scheduler = DeepAnalysisScheduler(max_inflight=2, promotion_confidence=0.85)
    scheduler.enqueue(
        ScheduledWindow(window_id="queued-1", flow_key=("1.1.1.1", 1, "2.2.2.2", 2, "TCP"), svm_confidence=0.99)
    )
    scheduler.enqueue(
        ScheduledWindow(window_id="queued-2", flow_key=("1.1.1.1", 3, "2.2.2.2", 4, "TCP"), svm_confidence=0.99)
    )
    scheduler.start_available()

    snapshot = build_deep_analysis_snapshot(
        completed_count=4,
        total_windows=10,
        scheduler=scheduler,
        replay_cursor={"packets_ingested": 2048, "total_packets": 4096},
        active_window_count=3,
    )

    assert snapshot["overall_progress"] == 75
    assert snapshot["stage_progress"] == 40
    assert snapshot["counters"] == {
        "completed": 4,
        "queued": 0,
        "inflight": 2,
        "total_windows": 10,
        "pending_promotion": 0,
    }
    assert snapshot["queue_depth"] == 2
    assert snapshot["message"] == "深度分析处理中"
    assert snapshot["replay_cursor"] == {"packets_ingested": 2048, "total_packets": 4096}
    assert snapshot["active_window_count"] == 3


def test_build_deep_analysis_snapshot_bounds_total_windows_and_clamps_progress():
    scheduler = DeepAnalysisScheduler(max_inflight=2, promotion_confidence=0.85)

    snapshot = build_deep_analysis_snapshot(
        completed_count=5,
        total_windows=0,
        scheduler=scheduler,
        replay_cursor={"packets_ingested": 1, "total_packets": 1},
        active_window_count=0,
    )

    assert snapshot["counters"]["total_windows"] == 1
    assert snapshot["stage_progress"] == 100
    assert snapshot["overall_progress"] == 90


def test_build_deep_analysis_snapshot_counts_queued_and_pending_promotion():
    scheduler = DeepAnalysisScheduler(max_inflight=2, promotion_confidence=0.85)
    scheduler.enqueue(
        ScheduledWindow(window_id="queued-1", flow_key=("3.3.3.3", 1, "4.4.4.4", 2, "TCP"), svm_confidence=0.99)
    )
    scheduler.enqueue(
        ScheduledWindow(window_id="pending-1", flow_key=("3.3.3.3", 3, "4.4.4.4", 4, "TCP"), svm_confidence=0.50)
    )

    snapshot = build_deep_analysis_snapshot(
        completed_count=0,
        total_windows=2,
        scheduler=scheduler,
        replay_cursor={"packets_ingested": 0, "total_packets": 0},
        active_window_count=0,
    )

    assert snapshot["counters"]["queued"] == 1
    assert snapshot["counters"]["pending_promotion"] == 1
