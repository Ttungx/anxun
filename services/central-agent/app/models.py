from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .security import validate_structured_intel


def utc_now_iso() -> str:
    # NOTE: microsecond precision is required — _normalize_timestamp outputs
    # timespec="microseconds" and timeline ordering within the same second
    # depends on sub-second differences.  Do NOT strip microseconds here.
    return datetime.now(timezone.utc).isoformat()


class ThreatItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threat_id: str | None = Field(default=None, max_length=128)
    title: str = Field(..., min_length=1, max_length=256)
    severity: str | None = Field(default=None, max_length=64)
    confidence: float | None = Field(default=None, ge=0, le=1)
    category: str | None = Field(default=None, max_length=128)
    summary: str | None = Field(default=None, max_length=4000)
    evidence: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence")
    @classmethod
    def validate_evidence(cls, value: dict[str, Any]) -> dict[str, Any]:
        validate_structured_intel(value)
        return value


class IncidentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_id: str = Field(..., min_length=1, max_length=256)
    headline: str = Field(..., min_length=1, max_length=512)
    final_label: str = Field(default="Unknown", max_length=128)
    risk_level: str = Field(default="low", max_length=32)
    supporting_threat_count: int = Field(default=0, ge=0)
    supporting_threat_ids: list[str] = Field(default_factory=list)
    top_evidence_signals: list[str] = Field(default_factory=list)
    primary_five_tuples: list[dict[str, Any]] = Field(default_factory=list)
    rationale: str | None = Field(default=None, max_length=4000)


class EdgeReportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="edge-intel/v1", max_length=64)
    summary: dict[str, Any] = Field(default_factory=dict)
    incidents: list[IncidentItem] = Field(default_factory=list)
    threats: list[ThreatItem] = Field(default_factory=list)
    statistics: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("summary", "statistics", "metrics", "context")
    @classmethod
    def validate_intel_blocks(cls, value: Any) -> Any:
        validate_structured_intel(value)
        return value

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        validate_structured_intel(value)
        return value


class EdgeReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(..., min_length=1, max_length=128)
    report_id: str | None = Field(default=None, max_length=128)
    source: str = Field(default="edge-agent", max_length=128)
    reported_at: datetime | None = None
    intel: EdgeReportPayload = Field(default_factory=EdgeReportPayload)

    @field_validator("edge_id", "source")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value

    def to_record(self) -> dict[str, Any]:
        reported_at = self.reported_at or datetime.now(timezone.utc)
        return {
            "report_id": self.report_id or str(uuid4()),
            "edge_id": self.edge_id,
            "source": self.source,
            "reported_at": reported_at.isoformat(),
            "received_at": utc_now_iso(),
            "report": self.intel.model_dump(mode="json"),
        }


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: dict[str, Any]
    flow_summary: dict[str, Any] = Field(default_factory=dict)
    edge_assessment: dict[str, Any] = Field(default_factory=dict)
    lightweight_evidence: dict[str, Any] = Field(default_factory=dict)
    local_context: dict[str, Any] = Field(default_factory=dict)
    retrieval_handle: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "identity",
        "flow_summary",
        "edge_assessment",
        "lightweight_evidence",
        "local_context",
        "retrieval_handle",
    )
    @classmethod
    def validate_event_blocks(cls, value: dict[str, Any]) -> dict[str, Any]:
        validate_structured_intel(value)
        return value


class EventPackageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(..., min_length=1, max_length=128)
    event_id: str = Field(..., min_length=1, max_length=128)
    flow_id: str = Field(..., min_length=1, max_length=128)
    session_id: str = Field(..., min_length=1, max_length=128)
    case_id: str | None = Field(default=None, max_length=128)
    source: str = Field(default="edge-agent", max_length=128)
    reported_at: datetime | None = None
    event: EventEnvelope

    @field_validator("edge_id", "event_id", "flow_id", "session_id", "source")
    @classmethod
    def strip_event_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value

    @field_validator("case_id")
    @classmethod
    def strip_case_id(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        return value or None

    def to_record(self) -> dict[str, Any]:
        reported_at = self.reported_at or datetime.now(timezone.utc)
        return {
            "event_id": self.event_id,
            "edge_id": self.edge_id,
            "flow_id": self.flow_id,
            "session_id": self.session_id,
            "case_id": self.case_id,
            "source": self.source,
            "reported_at": reported_at.isoformat(),
            "received_at": utc_now_iso(),
            "event": self.event.model_dump(mode="json"),
        }


class CorrectionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str = Field(..., min_length=1, max_length=128)
    case_id: str = Field(..., min_length=1, max_length=128)
    event_id: str = Field(..., min_length=1, max_length=128)
    edge_id: str = Field(..., min_length=1, max_length=128)
    flow_id: str = Field(..., min_length=1, max_length=128)
    edge_label: str = Field(..., min_length=1, max_length=256)
    edge_confidence: float | None = Field(default=None, ge=0, le=1)
    central_label: str = Field(..., min_length=1, max_length=256)
    central_confidence: float | None = Field(default=None, ge=0, le=1)
    correction_reason: str = Field(..., min_length=1, max_length=4000)
    review_notes: str | None = Field(default=None, max_length=4000)
    initial_evidence_summary: dict[str, Any] = Field(default_factory=dict)
    retrieved_context_summary: dict[str, Any] = Field(default_factory=dict)
    model_versions: dict[str, Any] = Field(default_factory=dict)
    review_status: str = Field(default="confirmed", min_length=1, max_length=64)
    created_at: str = Field(default_factory=utc_now_iso)

    @field_validator(
        "record_id",
        "case_id",
        "event_id",
        "edge_id",
        "flow_id",
        "edge_label",
        "central_label",
        "correction_reason",
        "review_status",
    )
    @classmethod
    def strip_correction_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value

    @field_validator("review_notes")
    @classmethod
    def strip_optional_review_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator(
        "initial_evidence_summary",
        "retrieved_context_summary",
        "model_versions",
    )
    @classmethod
    def validate_correction_blocks(cls, value: dict[str, Any]) -> dict[str, Any]:
        validate_structured_intel(value)
        return value


class EdgeAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(default="Summarize the most important risks and response priorities for this edge.")
    instructions: str = Field(default="")
    max_reports: int = Field(default=5, ge=1, le=50)

    @field_validator("question", "instructions")
    @classmethod
    def strip_prompts(cls, value: str) -> str:
        return value.strip()


class NetworkAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_ids: list[str] = Field(default_factory=list)
    question: str = Field(default="Compare edges, identify correlated risks, and recommend network-wide response priorities.")
    instructions: str = Field(default="")
    max_reports_per_edge: int = Field(default=3, ge=1, le=20)

    @field_validator("question", "instructions")
    @classmethod
    def strip_network_prompts(cls, value: str) -> str:
        return value.strip()

    @field_validator("edge_ids")
    @classmethod
    def validate_edge_ids(cls, value: list[str]) -> list[str]:
        cleaned = []
        seen: set[str] = set()
        for item in value:
            edge_id = item.strip()
            if not edge_id:
                raise ValueError("edge_ids must not contain empty values.")
            if edge_id in seen:
                continue
            seen.add(edge_id)
            cleaned.append(edge_id)
        return cleaned


class ReportStoredResponse(BaseModel):
    status: str
    report_id: str
    edge_id: str
    reported_at: str
    received_at: str


class EventStoredResponse(BaseModel):
    status: str
    event_id: str
    case_id: str
    edge_id: str
    reported_at: str
    received_at: str


class ReportEnvelope(BaseModel):
    report_id: str
    edge_id: str
    source: str | None = None
    reported_at: str
    received_at: str
    report: EdgeReportPayload


class EdgeListItem(BaseModel):
    edge_id: str
    report_count: int
    latest_reported_at: str | None = None
    latest_received_at: str | None = None


class AnalysisResponse(BaseModel):
    analysis_id: str
    scope: str
    edge_id: str | None = None
    edge_ids: list[str] = Field(default_factory=list)
    analyzed_report_count: int
    provider_response_id: str | None = None
    model: str
    analysis: dict[str, Any]
    source_reports: list[dict[str, Any]]


class EdgeListResponse(BaseModel):
    edges: list[EdgeListItem]


class EdgeReportsResponse(BaseModel):
    edge_id: str
    reports: list[ReportEnvelope]


class CaseRecord(BaseModel):
    case_id: str
    primary_event_id: str
    status: str
    priority: str
    edge_ids: list[str] = Field(default_factory=list)
    opened_at: str
    updated_at: str
    final_label: str | None = None
    final_confidence: float | None = None
    resolution_reason: str | None = None


class CaseTimelineEntry(BaseModel):
    timeline_id: str
    case_id: str
    entry_type: str
    agent_role: str | None = None
    runtime: str | None = None
    created_at: str
    payload: dict[str, Any] = Field(default_factory=dict)


class CaseActionRecord(BaseModel):
    action_id: str
    case_id: str
    edge_id: str
    event_id: str | None = None
    action_type: str
    status: str
    runtime: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    dispatched_at: str
    ack_at: str | None = None
    applied_at: str | None = None
    expires_at: str | None = None
    response: dict[str, Any] | None = None
    ack_payload: dict[str, Any] | None = None


class CaseTimelineResponse(BaseModel):
    case_id: str
    entries: list[CaseTimelineEntry] = Field(default_factory=list)


class CaseActionListResponse(BaseModel):
    case_id: str
    actions: list[CaseActionRecord] = Field(default_factory=list)


class ActionAckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applied: bool = False
    ack_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ack_payload")
    @classmethod
    def _validate_ack_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        validate_structured_intel(value)
        return value


class CaseListResponse(BaseModel):
    cases: list[CaseRecord] = Field(default_factory=list)


class CorrectionListResponse(BaseModel):
    records: list[CorrectionRecord] = Field(default_factory=list)


class HumanReviewRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=1, max_length=4000)
    requested_by: str = Field(default="analyst", min_length=1, max_length=256)

    @field_validator("reason", "requested_by")
    @classmethod
    def strip_request_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class HumanReviewSubmissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    final_label: str = Field(..., min_length=1, max_length=256)
    reason: str = Field(..., min_length=1, max_length=4000)
    notes: str | None = Field(default=None, max_length=4000)
    reviewer: str = Field(default="analyst", min_length=1, max_length=256)
    final_confidence: float | None = Field(default=1.0, ge=0, le=1)

    @field_validator("final_label", "reason", "reviewer")
    @classmethod
    def strip_submission_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value

    @field_validator("notes")
    @classmethod
    def strip_optional_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class HumanReviewResponse(BaseModel):
    status: str
    case: CaseRecord
    correction: CorrectionRecord | None = None
