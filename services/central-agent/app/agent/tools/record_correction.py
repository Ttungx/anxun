from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool, ToolError


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class RecordCorrectionParams(BaseModel):
    case_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    central_label: str = Field(..., min_length=1)
    edge_label: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    reasoning_trace: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("case_id", "event_id", "central_label", "edge_label", "reason")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class RecordCorrection(BaseTool):
    name = "record_correction"
    description = (
        "Record a correction when central's verdict differs from the edge label. "
        "Includes the full reasoning trace for future edge-model fine-tuning. "
        "Adjudication-only: call when central's final label differs from the edge's label."
    )
    params_model = RecordCorrectionParams

    async def execute_validated(
        self,
        case_id: str,
        event_id: str,
        central_label: str,
        edge_label: str,
        reason: str,
        reasoning_trace: list[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        if reasoning_trace is None:
            reasoning_trace = []

        events = self.deps.list_case_events(case_id)
        target = next((e for e in events if e.get("event_id") == event_id), None)
        if target is None:
            raise ToolError(f"event {event_id} not found in case {case_id}")

        edge_id = target.get("edge_id")
        flow_id = target.get("flow_id")
        event_payload = target.get("event", {})
        edge_assessment = event_payload.get("edge_assessment", {}) if isinstance(event_payload, dict) else {}
        edge_confidence = edge_assessment.get("edge_confidence") if isinstance(edge_assessment, dict) else None

        record = {
            "record_id": str(uuid4()),
            "case_id": case_id,
            "event_id": event_id,
            "edge_id": edge_id,
            "flow_id": flow_id or "unknown-flow",
            "edge_label": edge_label,
            "edge_confidence": edge_confidence,
            "central_label": central_label,
            "correction_reason": reason,
            "initial_evidence_summary": {"reasoning_trace": reasoning_trace},
            "review_status": "confirmed",
            "created_at": _now_iso(),
        }
        self.deps.insert_correction(record)
        return record
