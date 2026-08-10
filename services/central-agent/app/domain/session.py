from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from ..models import utc_now_iso

SESSION_STATUS_OPEN = "open"
SESSION_STATUS_CHECKPOINT = "checkpointed"
SESSION_STATUS_TERMINATED = "terminated"


@dataclass
class InvestigationSession:
    session_id: str
    case_id: str
    intent: str
    status: str = SESSION_STATUS_OPEN
    budget_total: int = 0
    budget_remaining: int = 0
    checkpoint: dict[str, Any] = field(default_factory=dict)
    runtime_ref: str | None = None
    model_ref: str | None = None
    opened_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    terminated_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SessionStore:
    """Additive Investigation Session persistence over ReportStore's SQLite."""

    def __init__(self, store: Any) -> None:
        self._store = store

    def create(
        self,
        *,
        case_id: str,
        intent: str,
        budget_total: int = 0,
        runtime_ref: str | None = None,
        model_ref: str | None = None,
        session_id: str | None = None,
    ) -> InvestigationSession:
        session = InvestigationSession(
            session_id=session_id or str(uuid4()),
            case_id=case_id,
            intent=intent,
            budget_total=budget_total,
            budget_remaining=budget_total,
            runtime_ref=runtime_ref,
            model_ref=model_ref,
        )
        self._store.upsert_investigation_session(session.to_dict())
        return session

    def checkpoint(
        self,
        session_id: str,
        *,
        checkpoint: dict[str, Any],
        budget_remaining: int | None = None,
        model_ref: str | None = None,
        status: str = SESSION_STATUS_CHECKPOINT,
    ) -> InvestigationSession | None:
        existing = self._store.get_investigation_session(session_id)
        if not existing:
            return None
        existing["checkpoint"] = dict(checkpoint or {})
        existing["status"] = status
        existing["updated_at"] = utc_now_iso()
        if budget_remaining is not None:
            existing["budget_remaining"] = int(budget_remaining)
        if model_ref is not None:
            existing["model_ref"] = model_ref
        self._store.upsert_investigation_session(existing)
        return InvestigationSession(**_session_kwargs(existing))

    def recover(self, session_id: str) -> InvestigationSession | None:
        """Rebuild execution state only; never auto-replay write tools."""
        existing = self._store.get_investigation_session(session_id)
        if not existing:
            return None
        return InvestigationSession(**_session_kwargs(existing))

    def terminate(
        self,
        session_id: str,
        *,
        reason: str,
        checkpoint: dict[str, Any] | None = None,
    ) -> InvestigationSession | None:
        existing = self._store.get_investigation_session(session_id)
        if not existing:
            return None
        existing["status"] = SESSION_STATUS_TERMINATED
        existing["terminated_reason"] = reason
        existing["updated_at"] = utc_now_iso()
        if checkpoint is not None:
            existing["checkpoint"] = dict(checkpoint)
        self._store.upsert_investigation_session(existing)
        return InvestigationSession(**_session_kwargs(existing))


def _session_kwargs(row: dict[str, Any]) -> dict[str, Any]:
    checkpoint = row.get("checkpoint") or {}
    if isinstance(checkpoint, str):
        try:
            checkpoint = json.loads(checkpoint)
        except json.JSONDecodeError:
            checkpoint = {}
    return {
        "session_id": row["session_id"],
        "case_id": row["case_id"],
        "intent": row.get("intent") or "",
        "status": row.get("status") or SESSION_STATUS_OPEN,
        "budget_total": int(row.get("budget_total") or 0),
        "budget_remaining": int(row.get("budget_remaining") or 0),
        "checkpoint": checkpoint if isinstance(checkpoint, dict) else {},
        "runtime_ref": row.get("runtime_ref"),
        "model_ref": row.get("model_ref"),
        "opened_at": row.get("opened_at") or utc_now_iso(),
        "updated_at": row.get("updated_at") or utc_now_iso(),
        "terminated_reason": row.get("terminated_reason"),
    }
