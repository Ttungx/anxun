from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ReplayCursor:
    packets_ingested: int = 0
    total_packets: int = 0


@dataclass
class TaskRuntimeSnapshot:
    task_id: str
    status: str
    stage: str
    overall_progress: int
    stage_progress: int
    stage_counters: dict[str, int] = field(default_factory=dict)
    last_progress_at: str | None = None
    updated_at: str | None = None
    stalled_reason: str | None = None
    recoverable: bool = True
    replay_cursor: dict[str, Any] = field(default_factory=dict)
    active_window_count: int = 0
    queue_depth: int = 0
    recent_stage_events: list[dict[str, Any]] = field(default_factory=list)
    per_edge_progress: dict[str, dict[str, Any]] = field(default_factory=dict)
