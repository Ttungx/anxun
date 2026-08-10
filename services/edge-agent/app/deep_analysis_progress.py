from __future__ import annotations

from typing import Any, Dict

from .deep_analysis_scheduler import DeepAnalysisScheduler


def build_deep_analysis_snapshot(
    *,
    completed_count: int,
    total_windows: int,
    scheduler: DeepAnalysisScheduler,
    replay_cursor: Dict[str, Any],
    active_window_count: int,
) -> Dict[str, Any]:
    safe_total_windows = max(total_windows, 1)
    overall_progress = 65 + int((completed_count / safe_total_windows) * 25)
    stage_progress = int((completed_count / safe_total_windows) * 100)
    counts = scheduler.snapshot_counts()
    counters = {
        "completed": completed_count,
        "queued": counts["queued"],
        "inflight": counts["inflight"],
        "total_windows": safe_total_windows,
        "pending_promotion": counts["pending_promotion"],
        "submitted": counts["submitted"],
        "analyzed": counts["analyzed"],
        "failed": counts["failed"],
    }
    return {
        "overall_progress": min(overall_progress, 90),
        "stage_progress": min(stage_progress, 100),
        "counters": counters,
        "message": "深度分析处理中",
        "replay_cursor": dict(replay_cursor),
        "active_window_count": active_window_count,
        # queue_depth must include pending so only-pending work is visible.
        "queue_depth": counts["queue_depth"],
    }
