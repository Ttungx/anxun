from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .evidence_cache import EvidenceCache
from .observation_policy import ObservationPolicy
from .task_manager import Task, TaskStage, build_runtime_snapshot, serialize_status


def build_task_status_payload(task: Task) -> dict[str, Any]:
    snapshot = build_runtime_snapshot(task)
    return {
        "task_id": snapshot.task_id,
        "status": snapshot.status,
        "stage": snapshot.stage,
        "progress": snapshot.overall_progress,
        "overall_progress": snapshot.overall_progress,
        "stage_progress": snapshot.stage_progress,
        "stage_counters": snapshot.stage_counters,
        "message": task.message,
        "last_progress_at": snapshot.last_progress_at,
        "updated_at": snapshot.updated_at,
        "recoverable": snapshot.recoverable,
        "replay_cursor": snapshot.replay_cursor,
        "active_window_count": snapshot.active_window_count,
        "queue_depth": snapshot.queue_depth,
        "recent_stage_events": snapshot.recent_stage_events,
        "per_edge_progress": snapshot.per_edge_progress,
    }


def build_active_task_payload(tasks: dict[str, Task]) -> list[dict[str, Any]]:
    active_statuses = {"pending", "active", "stalled"}
    items = []
    for task in tasks.values():
        snapshot = build_runtime_snapshot(task)
        if snapshot.status not in active_statuses:
            continue
        items.append(
            {
                "task_id": snapshot.task_id,
                "status": snapshot.status,
                "stage": snapshot.stage,
                "overall_progress": snapshot.overall_progress,
                "stage_progress": snapshot.stage_progress,
                "last_progress_at": snapshot.last_progress_at,
                "updated_at": snapshot.updated_at,
                "recoverable": snapshot.recoverable,
                "per_edge_progress": snapshot.per_edge_progress,
            }
        )
    items.sort(key=lambda item: item["updated_at"] or "", reverse=True)
    return items


def build_task_result_payload(task: Task) -> dict[str, Any] | None:
    task_status = serialize_status(task.status)

    if task_status == TaskStage.PENDING.value:
        return {
            "task_id": task.task_id,
            "status": "pending",
            "message": "Task is waiting to be processed",
        }

    if task_status == TaskStage.FAILED.value:
        return {
            "task_id": task.task_id,
            "status": "failed",
            "error": task.error,
        }

    if task_status != TaskStage.COMPLETED.value:
        return {
            "task_id": task.task_id,
            "status": task_status,
            "progress": task.overall_progress,
            "message": task.message,
        }

    return task.result


def build_context_response(
    *,
    evidence_cache: EvidenceCache,
    event_id: str,
    evidence_id: str,
    level: str,
) -> dict[str, Any]:
    try:
        payload = evidence_cache.get(event_id, evidence_id, level=level)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "INVALID_CONTEXT_LEVEL",
                "message": str(exc),
            },
        ) from exc
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "EVIDENCE_NOT_FOUND",
                "message": f"No cached evidence for event_id={event_id}, evidence_id={evidence_id}.",
            },
        ) from exc

    return {
        "event_id": event_id,
        "evidence_id": evidence_id,
        "level": level,
        "payload": payload,
    }


def execute_edge_action(
    *,
    observation_policy: ObservationPolicy,
    request: dict[str, Any],
) -> dict[str, Any]:
    try:
        return observation_policy.apply_action(request)
    except ValueError as exc:
        action_type = str(request.get("action_type") or "").strip()
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "UNSUPPORTED_ACTION",
                "message": f"Unsupported action `{action_type}`.",
            },
        ) from exc
