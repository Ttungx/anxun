from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .runtime_types import TaskRuntimeSnapshot


class TaskStage(str, Enum):
    """Detection task stage enum aligned with docs/references/api_specs.md."""

    PENDING = "pending"
    PACKET_INTAKE = "packet_intake"
    FLOW_SKETCH = "flow_sketch"
    FLOW_RECONSTRUCTION = "flow_reconstruction"
    SVM_PREFILTER = "svm_prefilter"
    WINDOWED_REASSEMBLY = "windowed_reassembly"
    DEEP_ANALYSIS = "deep_analysis"
    ARCHIVE_REPORT = "archive_report"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskStatus(BaseModel):
    task_id: str
    status: str
    stage: str
    progress: int
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = Field(default_factory=dict)
    message: str = ""
    created_at: str | None = None
    updated_at: str | None = None
    last_progress_at: str | None = None


@dataclass
class Task:
    task_id: str
    status: str = "pending"
    stage: TaskStage | str = TaskStage.PENDING
    progress: int = 0
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = field(default_factory=dict)
    message: str = "Task created"
    last_progress_at: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    pcap_path: Optional[str] = None
    pcap_size: int = 0
    result: Optional[dict] = None
    error: Optional[str] = None
    stalled_reason: Optional[str] = None
    replay_cursor: Dict[str, Any] = field(default_factory=dict)
    active_window_count: int = 0
    queue_depth: int = 0
    recent_stage_events: List[dict[str, Any]] = field(default_factory=list)


@dataclass
class AnomalyFlow:
    five_tuple: dict
    label: str
    confidence: float
    timestamp: str
    flow_metadata: dict
    token_info: dict


tasks: Dict[str, Task] = {}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def serialize_stage(stage: TaskStage | str) -> str:
    return stage.value if isinstance(stage, TaskStage) else str(stage)


def serialize_status(status: TaskStage | str) -> str:
    return status.value if isinstance(status, TaskStage) else str(status)


def serialize_timestamp(value: float | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return datetime.fromtimestamp(value, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_runtime_snapshot(task: Task) -> TaskRuntimeSnapshot:
    return TaskRuntimeSnapshot(
        task_id=task.task_id,
        status=serialize_status(task.status),
        stage=serialize_stage(task.stage),
        overall_progress=task.overall_progress,
        stage_progress=task.stage_progress,
        stage_counters=dict(task.stage_counters),
        last_progress_at=task.last_progress_at,
        updated_at=serialize_timestamp(task.updated_at),
        stalled_reason=task.stalled_reason,
        recoverable=serialize_status(task.status) in {"pending", "active", "stalled"},
        replay_cursor=dict(task.replay_cursor),
        active_window_count=task.active_window_count,
        queue_depth=task.queue_depth,
        recent_stage_events=list(task.recent_stage_events),
        per_edge_progress={},
    )


def update_task_progress(
    task: Task,
    *,
    stage: TaskStage,
    overall_progress: int,
    stage_progress: int,
    counters: Dict[str, int],
    message: str,
    replay_cursor: Dict[str, Any] | None = None,
    active_window_count: int | None = None,
    queue_depth: int | None = None,
    stalled_reason: str | None = None,
) -> None:
    previous_stage = serialize_stage(task.stage)
    task.status = "active"
    task.stage = stage
    task.progress = overall_progress
    task.overall_progress = overall_progress
    task.stage_progress = stage_progress
    task.stage_counters = counters
    task.message = message
    task.last_progress_at = utc_now_iso()
    task.updated_at = time.time()
    task.stalled_reason = stalled_reason
    if replay_cursor is not None:
        task.replay_cursor = dict(replay_cursor)
    if active_window_count is not None:
        task.active_window_count = active_window_count
    if queue_depth is not None:
        task.queue_depth = queue_depth
    current_stage = serialize_stage(stage)
    if previous_stage != current_stage:
        task.recent_stage_events.append(
            {
                "stage": current_stage,
                "message": message,
                "timestamp": task.last_progress_at,
            }
        )
        task.recent_stage_events = task.recent_stage_events[-8:]
