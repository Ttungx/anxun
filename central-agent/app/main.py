from __future__ import annotations

import logging
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .edge_client import EdgeClient
from .llm_client import ExternalLLMClient
from .models import (
    ActionAckRequest,
    AnalysisResponse,
    CaseActionListResponse,
    CaseActionRecord,
    CaseListResponse,
    CaseRecord,
    CaseTimelineEntry,
    CaseTimelineResponse,
    CorrectionListResponse,
    CorrectionRecord,
    EdgeAnalyzeRequest,
    EdgeListItem,
    EdgeListResponse,
    EdgeReportIn,
    EdgeReportsResponse,
    EventPackageIn,
    EventStoredResponse,
    NetworkAnalyzeRequest,
    ReportEnvelope,
    ReportStoredResponse,
)
from .review_runtime import (
    build_langgraph_runtime,
    build_legacy_runtime,
    resolve_review_runtime_name,
    validate_review_runtime_name,
)
from .storage import ReportStore


def create_logger() -> logging.Logger:
    logger = logging.getLogger("central-agent")
    if logger.handlers:
        return logger

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


class CaseReviewResponse(BaseModel):
    case_id: str
    decision: str
    final_label: str | None = None
    final_confidence: float | None = None
    reason: str | None = None
    context: dict[str, Any] | None = None


class CaseDetailResponse(BaseModel):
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
    correlation_summary: dict[str, Any] = Field(default_factory=dict)
    events: list[dict[str, Any]] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    review: dict[str, Any] = Field(default_factory=dict)
    runtime: str | None = None
    decision_trace: list[dict[str, Any]] = Field(default_factory=list)
    actions: list[CaseActionRecord] = Field(default_factory=list)


class ActionAckResponse(BaseModel):
    status: str
    action: CaseActionRecord


logger = create_logger()
store = ReportStore(os.getenv("CENTRAL_AGENT_DB_PATH", "/app/data/central-agent.db"))
llm_client = ExternalLLMClient()
edge_client = EdgeClient()

def get_review_runtime(runtime_override: str | None = None):
    # When an FastAPI endpoint forwards a missing Query(default=None), `runtime_override`
    # may arrive as a non-string default sentinel. Only treat real strings as overrides.
    if isinstance(runtime_override, str) and runtime_override.strip():
        runtime_name = validate_review_runtime_name(runtime_override)
    else:
        runtime_name = resolve_review_runtime_name()
    if runtime_name == "legacy":
        return build_legacy_runtime(store=store, llm_client=llm_client, edge_client=edge_client)
    if runtime_name == "langgraph":
        return build_langgraph_runtime(store=store, llm_client=llm_client, edge_client=edge_client)
    raise HTTPException(
        status_code=500,
        detail={
            "error_code": "REVIEW_RUNTIME_UNSUPPORTED",
            "message": f"Unsupported CENTRAL_AGENT_REVIEW_RUNTIME: {runtime_name!r}",
            "runtime": runtime_name,
        },
    )


async def startup_event() -> None:
    validate_review_runtime_name(resolve_review_runtime_name())
    store.initialize()
    logger.info("central-agent store initialized")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await startup_event()
    yield


app = FastAPI(
    title="Tanwei Central Agent",
    description="Cloud-side structured intelligence archive and analysis service",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, object]:
    return {
        "status": "healthy",
        "service": "central-agent",
        "version": "1.0.0",
        "external_llm_configured": llm_client.configured,
    }


@app.post("/api/v1/reports", response_model=ReportStoredResponse, status_code=201)
async def create_report(request: EdgeReportIn) -> ReportStoredResponse:
    record = request.to_record()
    try:
        store.insert_report(record)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "REPORT_ID_CONFLICT",
                "message": f"Report `{record['report_id']}` already exists.",
            },
        ) from exc
    except Exception as exc:  # sqlite uniqueness or IO problems
        logger.exception("failed to store report")
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "REPORT_STORE_FAILED",
                "message": f"Failed to store report: {exc}",
            },
        ) from exc

    return ReportStoredResponse(
        status="stored",
        report_id=record["report_id"],
        edge_id=record["edge_id"],
        reported_at=record["reported_at"],
        received_at=record["received_at"],
    )


@app.post("/api/v1/events", response_model=EventStoredResponse, status_code=201)
async def create_event(request: EventPackageIn) -> EventStoredResponse:
    record = request.to_record()
    try:
        stored = store.insert_event(record)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "EVENT_ID_CONFLICT",
                "message": f"Event `{record['event_id']}` already exists.",
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "EVENT_VALIDATION_FAILED",
                "message": str(exc),
            },
        ) from exc
    except Exception as exc:
        logger.exception("failed to store event")
        raise HTTPException(
            status_code=500,
            detail={
                "error_code": "EVENT_STORE_FAILED",
                "message": f"Failed to store event: {exc}",
            },
        ) from exc
    return EventStoredResponse(**stored)


@app.get("/api/v1/cases", response_model=CaseListResponse)
async def list_cases(
    limit: int = Query(default=20, ge=1, le=100),
) -> CaseListResponse:
    return CaseListResponse(cases=[CaseRecord(**item) for item in store.list_cases(limit=limit)])


@app.get("/api/v1/cases/{case_id}", response_model=CaseDetailResponse)
async def get_case(case_id: str) -> CaseDetailResponse:
    case = store.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )

    events = store.list_case_events(case_id)
    timeline = store.list_case_timeline(case_id, limit=200)
    actions = [CaseActionRecord(**item) for item in store.list_case_actions(case_id, limit=200)]
    return CaseDetailResponse(
        **case,
        events=events,
        timeline=timeline,
        correlation_summary=store.build_correlation_summary(case_id),
        review=_latest_review_entry(timeline),
        runtime=_latest_runtime(timeline),
        decision_trace=_decision_trace(timeline),
        actions=actions,
    )


@app.get("/api/v1/cases/{case_id}/timeline", response_model=CaseTimelineResponse)
async def get_case_timeline(
    case_id: str,
    role: str | None = Query(default=None, max_length=64),
    since: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=200, ge=1, le=500),
) -> CaseTimelineResponse:
    if not store.get_case(case_id):
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    try:
        timeline = store.list_case_timeline(
            case_id,
            limit=limit,
            agent_role=role,
            since=since,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "CASE_TIMELINE_FILTER_INVALID",
                "message": str(exc),
            },
        ) from exc
    return CaseTimelineResponse(
        case_id=case_id,
        entries=[CaseTimelineEntry(**item) for item in timeline],
    )


@app.get("/api/v1/cases/{case_id}/actions", response_model=CaseActionListResponse)
async def list_case_actions(
    case_id: str,
    limit: int = Query(default=100, ge=1, le=500),
) -> CaseActionListResponse:
    if not store.get_case(case_id):
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    actions = store.list_case_actions(case_id, limit=limit)
    return CaseActionListResponse(
        case_id=case_id,
        actions=[CaseActionRecord(**item) for item in actions],
    )


@app.post(
    "/api/v1/cases/{case_id}/actions/{action_id}/ack",
    response_model=ActionAckResponse,
)
async def ack_case_action(
    case_id: str,
    action_id: str,
    request: ActionAckRequest,
) -> ActionAckResponse:
    existing = store.get_case_action(action_id)
    if not existing:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_ACTION_NOT_FOUND",
                "message": f"Action `{action_id}` does not exist.",
            },
        )
    if existing["case_id"] != case_id:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_ACTION_NOT_FOUND",
                "message": f"Action `{action_id}` is not attached to case `{case_id}`.",
            },
        )
    try:
        updated = store.record_action_ack(
            case_id=case_id,
            action_id=action_id,
            ack_payload=request.ack_payload,
            applied=request.applied,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "CASE_ACTION_ACK_INVALID",
                "message": str(exc),
            },
        ) from exc
    entry_type = (
        "observation_adjusted" if request.applied else "action_acknowledged"
    )
    store.append_timeline_entry(
        case_id,
        entry_type,
        {
            "action_id": action_id,
            "action_type": updated["action_type"],
            "edge_id": updated["edge_id"],
            "status": updated["status"],
            "ack_payload": updated.get("ack_payload") or {},
        },
        agent_role="edge",
        runtime=updated.get("runtime"),
    )
    return ActionAckResponse(
        status="ok",
        action=CaseActionRecord(**updated),
    )


@app.post("/api/v1/cases/{case_id}/review", response_model=CaseReviewResponse)
async def review_case(
    case_id: str,
    runtime: str | None = Query(default=None, max_length=64),
) -> CaseReviewResponse:
    runtime_override = runtime if isinstance(runtime, str) and runtime.strip() else None
    try:
        runtime_impl = get_review_runtime(runtime_override=runtime_override)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "REVIEW_RUNTIME_UNSUPPORTED",
                "message": str(exc),
            },
        ) from exc
    result = await runtime_impl.review_case(case_id)
    return CaseReviewResponse(**result)


@app.get("/api/v1/corrections", response_model=CorrectionListResponse)
async def list_corrections(
    limit: int = Query(default=20, ge=1, le=100),
) -> CorrectionListResponse:
    return CorrectionListResponse(
        records=[CorrectionRecord(**item) for item in store.list_corrections(limit=limit)]
    )


@app.get("/api/v1/edges", response_model=EdgeListResponse)
async def list_edges() -> EdgeListResponse:
    return EdgeListResponse(edges=[EdgeListItem(**item) for item in store.list_edges()])


@app.get("/api/v1/edges/{edge_id}/reports", response_model=EdgeReportsResponse)
async def list_edge_reports(
    edge_id: str,
    limit: int = Query(default=20, ge=1, le=100),
) -> EdgeReportsResponse:
    reports = [ReportEnvelope(**item) for item in store.list_reports(edge_id=edge_id, limit=limit)]
    return EdgeReportsResponse(edge_id=edge_id, reports=reports)


@app.get("/api/v1/edges/{edge_id}/reports/latest", response_model=ReportEnvelope)
async def latest_edge_report(edge_id: str) -> ReportEnvelope:
    report = store.latest_report(edge_id=edge_id)
    if not report:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "EDGE_REPORT_NOT_FOUND",
                "message": f"No reports found for edge_id `{edge_id}`.",
            },
        )
    return ReportEnvelope(**report)


@app.post("/api/v1/edges/{edge_id}/analyze", response_model=AnalysisResponse)
async def analyze_edge(edge_id: str, request: EdgeAnalyzeRequest) -> AnalysisResponse:
    reports = store.list_reports(edge_id=edge_id, limit=request.max_reports)
    if not reports:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "EDGE_REPORT_NOT_FOUND",
                "message": f"No reports found for edge_id `{edge_id}`.",
            },
        )

    intel_bundle = {
        "edge_id": edge_id,
        "instructions": request.instructions,
        "report_count": len(reports),
        "reports": [item["report"] for item in reports],
    }
    llm_result = await llm_client.analyze(scope="edge", question=request.question, intel_bundle=intel_bundle)
    return AnalysisResponse(
        analysis_id=str(uuid4()),
        scope="edge",
        edge_id=edge_id,
        edge_ids=[edge_id],
        analyzed_report_count=len(reports),
        provider_response_id=llm_result["provider_response_id"],
        model=llm_result["model"],
        analysis=llm_result["analysis"],
        source_reports=_source_refs(reports),
    )


@app.post("/api/v1/network/analyze", response_model=AnalysisResponse)
async def analyze_network(request: NetworkAnalyzeRequest) -> AnalysisResponse:
    report_map = store.network_reports(
        edge_ids=request.edge_ids or None,
        max_reports_per_edge=request.max_reports_per_edge,
    )
    if not report_map:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "NETWORK_REPORTS_NOT_FOUND",
                "message": "No archived reports found for the requested network scope.",
            },
        )

    flattened_reports = [report for reports in report_map.values() for report in reports]
    intel_bundle = {
        "instructions": request.instructions,
        "edge_count": len(report_map),
        "edges": {
            edge_id: [item["report"] for item in reports]
            for edge_id, reports in report_map.items()
        },
    }
    llm_result = await llm_client.analyze(scope="network", question=request.question, intel_bundle=intel_bundle)
    return AnalysisResponse(
        analysis_id=str(uuid4()),
        scope="network",
        edge_ids=list(report_map.keys()),
        analyzed_report_count=len(flattened_reports),
        provider_response_id=llm_result["provider_response_id"],
        model=llm_result["model"],
        analysis=llm_result["analysis"],
        source_reports=_source_refs(flattened_reports),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    payload = {"status": "error", **detail}
    return JSONResponse(status_code=exc.status_code, content=payload)


def _source_refs(reports: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {
            "report_id": report["report_id"],
            "edge_id": report["edge_id"],
            "reported_at": report["reported_at"],
            "source": report.get("source"),
        }
        for report in reports
    ]


def _latest_review_entry(timeline: list[dict[str, Any]]) -> dict[str, Any]:
    for item in reversed(timeline):
        entry_type = item.get("entry_type")
        payload = item.get("payload")
        if entry_type == "case_reviewed" and isinstance(payload, dict):
            return payload
        if entry_type == "context_requested" and isinstance(payload, dict):
            return {"decision": "request_more_context", **payload}
    return {}


def _latest_runtime(timeline: list[dict[str, Any]]) -> str | None:
    for item in reversed(timeline):
        runtime = item.get("runtime")
        if isinstance(runtime, str) and runtime.strip():
            return runtime
    return None


def _decision_trace(timeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact sequence of (agent_role, entry_type, runtime, created_at) for UIs."""
    trace: list[dict[str, Any]] = []
    for item in timeline:
        entry_type = item.get("entry_type")
        if entry_type not in {
            "event_ingested",
            "context_requested",
            "context_received",
            "context_attached",
            "case_reviewed",
            "edge_action_dispatched",
            "action_acknowledged",
            "observation_adjusted",
            "correction_recorded",
        }:
            continue
        trace.append(
            {
                "entry_type": entry_type,
                "agent_role": item.get("agent_role"),
                "runtime": item.get("runtime"),
                "created_at": item.get("created_at"),
            }
        )
    return trace
