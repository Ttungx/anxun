from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from contextlib import suppress
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .edge_client import EdgeClient
from .llm_client import ExternalLLMClient
from .agent.intent_router import IntentRouter
from .agent.result import to_analysis_response, to_chat_response
from .agent.runner import CentralAgentRunner
from .agent.tool_registry import ToolRegistry
from .agent.tools.dispatch_edge_action import DispatchEdgeAction
from .agent.tools.fetch_edge_context import FetchEdgeContext
from .agent.tools.get_edge_posture import GetEdgePosture
from .agent.tools.read_correlation import GetCorrelation
from .agent.tools.read_flow_intel import GetFlowIntel
from .agent.tools.record_correction import RecordCorrection
from .agent.tools.resolve_case import ResolveCase
from .agent.tools.search_threat_history import SearchThreatHistory
from .adjudication_helpers import (
    REVIEW_RUNTIME_NAME,
    append_review_timeline,
    build_correction_record,
    build_review_context,
    extract_adjudication,
    runner_recorded_correction,
)
from .batch_adjudicator import BatchAdjudicator
from .case_view import build_case_view_bundle
from .context_compiler import context_shadow_enabled
from .context_jit import compile_jit_context_frame
from .cross_edge_correlator import correlate_cross_edge
from .domain import (
    DomainCommand,
    DomainCommandService,
    SessionStore,
    domain_feature_enabled,
)
from .domain.commands import (
    COMMAND_REQUEST_HUMAN_REVIEW,
    COMMAND_RESOLVE_CASE,
    COMMAND_SUBMIT_HUMAN_REVIEW,
)
from .memory_schema import (
    ATTACH_DECISION,
    MERGE_DECISION,
    CaseAssignmentDecision,
    CaseViewBundle,
    extract_memory_fingerprint,
)
from .retrieval import (
    extract_behavior_signature,
    recall_and_decide,
    record_assignment_decision,
)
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
    HumanReviewRequestIn,
    HumanReviewResponse,
    HumanReviewSubmissionIn,
    NetworkAnalyzeRequest,
    ReportEnvelope,
    ReportStoredResponse,
    utc_now_iso,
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


class ChatRequest(BaseModel):
    message: str
    scope: str = "network"
    edge_id: str | None = None


class ChatMessageRecord(BaseModel):
    message_id: str
    role: str
    content: str
    timestamp: str


class ChatResponse(BaseModel):
    message_id: str
    reply: str
    analysis: dict[str, Any] | None = None
    timestamp: str


logger = create_logger()
store = ReportStore(os.getenv("CENTRAL_AGENT_DB_PATH", "/app/data/central-agent.db"))
llm_client = ExternalLLMClient()
edge_client = EdgeClient()


def get_domain_commands() -> DomainCommandService:
    """Build against the current module ``store``.

    Tests often replace ``main.store`` after import; a module-level service
    constructed at import time would keep the old handle and break parity.
    """
    return DomainCommandService(store)


def get_session_store() -> SessionStore:
    return SessionStore(store)
_chat_history: list[dict[str, str]] = []
LOW_SIGNAL_LABELS = {"unknown", "other", "uncertain", "unclassified"}
TRACK_ENTITY_CONFIDENCE_THRESHOLD = 0.9
BATCH_ADJUDICATOR_ENABLED = os.getenv("CENTRAL_AGENT_BATCH_ADJUDICATOR_ENABLED", "true").strip().lower() in ("true", "1", "yes")
BATCH_ADJUDICATOR_INTERVAL = float(os.getenv("CENTRAL_AGENT_BATCH_ADJUDICATOR_INTERVAL", "30"))
BATCH_ADJUDICATOR_CONCURRENCY = int(os.getenv("CENTRAL_AGENT_BATCH_ADJUDICATOR_CONCURRENCY", "3"))
CROSS_EDGE_CORRELATION_ENABLED = os.getenv("CENTRAL_AGENT_CROSS_EDGE_CORRELATION_ENABLED", "true").strip().lower() in ("true", "1", "yes")
CROSS_EDGE_CORRELATION_HOURS = int(os.getenv("CENTRAL_AGENT_CROSS_EDGE_CORRELATION_HOURS", "24"))
_background_tasks: set[asyncio.Task[Any]] = set()


def _build_tool_registry() -> ToolRegistry:
    """Register all tools. The per-intent whitelist (IntentRouter) gates which
    tools each intent may actually invoke, so registering the write tools here
    is safe: investigate/advise cannot reach them, only adjudicate can.
    """
    registry = ToolRegistry()
    for tool_cls in (
        GetFlowIntel,
        GetCorrelation,
        FetchEdgeContext,
        SearchThreatHistory,
        GetEdgePosture,
        DispatchEdgeAction,
        ResolveCase,
        RecordCorrection,
    ):
        registry.register(tool_cls)
    return registry


class AgentDeps:
    """Aggregate store + edge_client, exposing the duck-typed methods the
    read-only AND write tools call. The write-tool methods (resolve_case,
    insert_correction, dispatch_action) are reachable only when the
    adjudicate intent's tool whitelist permits them.

    FND-02: resolve_case goes through DomainCommandService when the command
    feature gate is enabled; otherwise the legacy store adapter is used.
    """

    def __init__(
        self,
        store: ReportStore,
        edge_client: EdgeClient,
        *,
        domain_service: DomainCommandService | None = None,
    ) -> None:
        self._store = store
        self._edge_client = edge_client
        self._domain = domain_service

    def list_case_events(self, case_id: str):
        return self._store.list_case_events(case_id)

    def build_correlation_summary(self, case_id: str):
        return self._store.build_correlation_summary(case_id)

    def search_threat_history(self, **kwargs):
        return self._store.search_threat_history(**kwargs)

    def get_edge_posture(self, edge_id: str, **kwargs):
        return self._store.get_edge_posture(edge_id, **kwargs)

    def get_case(self, case_id: str):
        return self._store.get_case(case_id)

    async def request_context(self, **kwargs):
        return await self._edge_client.request_context(**kwargs)

    def resolve_case(self, case_id: str, *args, **kwargs):
        if self._domain is not None and domain_feature_enabled("COMMAND", "true"):
            # Support both positional and keyword styles used by tools/callers.
            final_label = kwargs.get("final_label")
            final_confidence = kwargs.get("final_confidence")
            resolution_reason = kwargs.get("resolution_reason")
            status = kwargs.get("status", "resolved")
            if args:
                # legacy positional: (final_label?) — tools use keywords only.
                pass
            result = self._domain.execute(
                DomainCommand(
                    command_type=COMMAND_RESOLVE_CASE,
                    case_id=case_id,
                    actor="agent",
                    role="agent",
                    runtime="central-agent-runner",
                    payload={
                        "final_label": final_label,
                        "final_confidence": final_confidence,
                        "resolution_reason": resolution_reason,
                        "status": status,
                        "evidence_refs": kwargs.get("evidence_refs") or [],
                    },
                )
            )
            if not result.ok:
                raise RuntimeError(result.error or "domain resolve_case failed")
            return result.case_snapshot
        return self._store.resolve_case(case_id, *args, **kwargs)

    def insert_correction(self, record):
        return self._store.insert_correction(record)

    async def dispatch_action(self, **kwargs):
        return await self._edge_client.dispatch_action(**kwargs)


tool_registry = _build_tool_registry()


def get_agent_deps() -> AgentDeps:
    return AgentDeps(store, edge_client, domain_service=get_domain_commands())


def get_runner() -> CentralAgentRunner:
    return CentralAgentRunner(
        llm_client=llm_client,
        tool_registry=tool_registry,
        intent_router=IntentRouter(),
        store=store,
        deps=get_agent_deps(),
        session_store=get_session_store() if domain_feature_enabled("SESSION", "true") else None,
    )


def _append_review_timeline(
    *,
    case_id: str,
    entry_type: str,
    payload: dict[str, Any],
    agent_role: str,
) -> None:
    append_review_timeline(
        store,
        case_id=case_id,
        entry_type=entry_type,
        payload=payload,
        agent_role=agent_role,
    )


_build_correction_record = build_correction_record
_build_review_context = build_review_context
_extract_adjudication = extract_adjudication
_runner_recorded_correction = runner_recorded_correction

def validate_review_runtime_override(runtime_override: str | None) -> None:
    if isinstance(runtime_override, str) and runtime_override.strip():
        raise ValueError(
            "Unsupported review runtime override: "
            f"{runtime_override.strip().lower()!r}. /review now uses CentralAgentRunner only."
        )


async def startup_event() -> None:
    store.initialize()
    logger.info("central-agent store initialized")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await startup_event()
    if BATCH_ADJUDICATOR_ENABLED:
        adjudicator = BatchAdjudicator(
            store=store,
            runner_factory=get_runner,
            interval_seconds=BATCH_ADJUDICATOR_INTERVAL,
            max_concurrency=BATCH_ADJUDICATOR_CONCURRENCY,
            enabled=True,
            adjudication_enabled=llm_client.configured,
            correlation_enabled=CROSS_EDGE_CORRELATION_ENABLED,
            correlation_hours=CROSS_EDGE_CORRELATION_HOURS,
        )
        app.state.batch_adjudicator = adjudicator
        task = asyncio.create_task(adjudicator.run_forever())
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        logger.info(
            "batch adjudicator started (interval=%ss, concurrency=%s)",
            BATCH_ADJUDICATOR_INTERVAL,
            BATCH_ADJUDICATOR_CONCURRENCY,
        )
    try:
        yield
    finally:
        for task in list(_background_tasks):
            task.cancel()
        for task in list(_background_tasks):
            with suppress(asyncio.CancelledError):
                await task
        _background_tasks.clear()
        if hasattr(app.state, "batch_adjudicator"):
            delattr(app.state, "batch_adjudicator")


app = FastAPI(
    title="Tanwei Central Agent",
    description="Cloud-side structured intelligence archive and analysis service",
    version="2.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, object]:
    return {
        "status": "healthy",
        "service": "central-agent",
        "version": "2.0.0",
        "external_llm_configured": llm_client.configured,
    }


@app.get("/api/v1/observability/summary")
async def observability_summary() -> dict[str, Any]:
    return store.build_observability_summary()


@app.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics() -> PlainTextResponse:
    summary = store.build_observability_summary()
    return PlainTextResponse(
        _render_prometheus_metrics(summary),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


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


def _build_ingest_assignment_decision(
    record: dict[str, Any],
) -> tuple[CaseAssignmentDecision, dict[str, Any]] | None:
    """Build the ingest-time recall decision without mutating storage.

    This runs before insert so attach/merge can affect the actual case
    assignment, not just write an audit entry after a new case is already made.
    Every failure is logged but never raised — ingest must always succeed for
    the edge closed-loop (spec §9.3).

    Returns ``(decision, retrieval_meta)``, or ``None`` if recall could not run.
    """
    event_id = record.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        return None
    event_payload = record.get("event")
    if not isinstance(event_payload, dict):
        event_payload = {}
    try:
        fingerprint = extract_memory_fingerprint(
            event_id=event_id,
            edge_id=record.get("edge_id") or "",
            flow_id=record.get("flow_id") or "",
            session_id=record.get("session_id") or "",
            event_payload=event_payload,
        )
        behavior_signature = extract_behavior_signature(event_payload) or None
        decision, _recalled, meta = recall_and_decide(
            store,
            fingerprint,
            exclude_event_id=event_id,
            behavior_signature=behavior_signature,
        )
        return decision, meta
    except Exception:
        logger.exception(
            "ingest assignment-decision recall failed for event %s; "
            "ingest continues (edge closed-loop protected)",
            event_id,
        )
        return None


def _assignment_target_case_id(decision: CaseAssignmentDecision) -> str | None:
    if decision.decision in {ATTACH_DECISION, MERGE_DECISION}:
        return decision.target_case_id
    return None


def _record_ingest_assignment_decision(
    record: dict[str, Any],
    case_id: str,
    assignment: tuple[CaseAssignmentDecision, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Write ingest-time assignment audit after the event is stored."""
    event_id = record.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        return None
    try:
        assignment = assignment or _build_ingest_assignment_decision(record)
        if assignment is None:
            return None
        decision, meta = assignment
        return record_assignment_decision(
            store,
            case_id=case_id,
            event_id=event_id,
            decision=decision,
            retrieval_meta=meta,
        )
    except Exception:
        logger.exception(
            "ingest assignment-decision audit failed for event %s; "
            "ingest continues (edge closed-loop protected)",
            event_id,
        )
        return None


@app.post("/api/v1/events", response_model=EventStoredResponse, status_code=201)
async def create_event(request: EventPackageIn) -> EventStoredResponse:
    record = request.to_record()
    assignment = await asyncio.to_thread(_build_ingest_assignment_decision, record)
    target_case_id = (
        _assignment_target_case_id(assignment[0]) if assignment is not None else None
    )
    if target_case_id and not record.get("case_id"):
        record = dict(record)
        record["case_id"] = target_case_id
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
    if CROSS_EDGE_CORRELATION_ENABLED:
        try:
            batch = getattr(app.state, "batch_adjudicator", None)
            if batch is not None:
                batch.notify_work()
            else:
                await asyncio.to_thread(
                    correlate_cross_edge,
                    store,
                    hours=CROSS_EDGE_CORRELATION_HOURS,
                )
        except Exception:
            logger.exception("cross-edge correlation failed")
    # Task 4: ingest-time structured recall + assignment-decision audit.
    # Records relation edges + timeline entry for replayability. Runs in a
    # worker thread (synchronous DB I/O) and never blocks ingest.
    try:
        await asyncio.to_thread(
            _record_ingest_assignment_decision,
            record,
            stored["case_id"],
            assignment,
        )
    except Exception:
        logger.exception("ingest-time assignment decision audit failed")
    return EventStoredResponse(**stored)


@app.get("/api/v1/cases", response_model=CaseListResponse)
async def list_cases(
    limit: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None, max_length=64),
) -> CaseListResponse:
    normalized_limit = limit if isinstance(limit, int) else 20
    normalized_status = status if isinstance(status, str) and status.strip() else None
    return CaseListResponse(
        cases=[
            CaseRecord(**item)
            for item in store.list_cases(limit=normalized_limit, status=normalized_status)
        ]
    )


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


@app.get("/api/v1/cases/{case_id}/jit-context")
async def get_jit_context(
    case_id: str,
    timeline_limit: int | None = Query(default=None, ge=1, le=200),
) -> dict[str, Any]:
    """Shadow-only JIT Context pull. Default off; never writes; not a runner payload."""
    if not context_shadow_enabled():
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CONTEXT_SHADOW_DISABLED",
                "message": "JIT context shadow pull is disabled.",
            },
        )
    if not store.get_case(case_id):
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    _bundle, frame = await asyncio.to_thread(
        compile_jit_context_frame,
        store,
        case_id,
        timeline_limit=timeline_limit,
    )
    return frame.to_dict()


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
        validate_review_runtime_override(runtime_override)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "REVIEW_RUNTIME_UNSUPPORTED",
                "message": str(exc),
            },
        ) from exc
    result = await review_case_with_runner(case_id)
    return CaseReviewResponse(**result)


async def review_case_with_runner(case_id: str) -> dict[str, Any]:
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
    if not events:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_EVENTS_NOT_FOUND",
                "message": f"Case `{case_id}` has no events to review.",
            },
        )

    correlation = store.build_correlation_summary(case_id)
    # Resolve the primary event by primary_event_id (consistent with the
    # human-review and batch paths).  After a cross-edge merge, events[0]
    # may belong to the absorbed source case, not the target case.
    primary_event_id = case.get("primary_event_id")
    primary_event = next(
        (event for event in events if event.get("event_id") == primary_event_id),
        events[0],
    )
    event_payload = primary_event.get("event", {})
    edge_assessment = event_payload.get("edge_assessment", {})
    retrieval_handle = event_payload.get("retrieval_handle", {})

    edge_label = str(edge_assessment.get("edge_label", "Unknown"))
    available_levels = _normalize_levels(retrieval_handle.get("available_levels", []))
    evidence_id = retrieval_handle.get("evidence_id")
    retrieval_ready = (
        isinstance(evidence_id, str)
        and bool(evidence_id.strip())
        and bool(available_levels)
    )
    context_already_pending = False
    if retrieval_ready:
        context_already_pending = _context_request_is_pending(
            case_id=case_id,
            event_id=primary_event["event_id"],
            evidence_id=evidence_id.strip(),
        )

    if (
        retrieval_ready
        and not context_already_pending
        and _should_request_context(edge_label=edge_label, event_payload=event_payload)
    ):
        context = await _request_more_context(
            case_id=case_id,
            primary_event=primary_event,
            evidence_id=evidence_id.strip(),
            available_levels=available_levels,
            reason="edge_signal_low",
        )
        await _dispatch_edge_action(
            case_id=case_id,
            primary_event=primary_event,
            action_type="increase_observation",
            payload={},
        )
        return {
            "case_id": case_id,
            "decision": "request_more_context",
            "context": context,
        }

    analysis = await _adjudicate_with_runner(
        case_id=case_id,
        bundle=build_case_view_bundle(
            store,
            case_id,
            exclude_event_id=primary_event.get("event_id"),
        ),
        edge_label=edge_label,
        edge_confidence=edge_assessment.get("edge_confidence"),
    )

    if domain_feature_enabled("COMMAND", "true"):
        result = get_domain_commands().execute(
            DomainCommand(
                command_type=COMMAND_RESOLVE_CASE,
                case_id=case_id,
                actor="http-review",
                role="review",
                runtime=REVIEW_RUNTIME_NAME,
                payload={
                    "final_label": analysis["final_label"],
                    "final_confidence": analysis["confidence"],
                    "resolution_reason": analysis["reason"],
                    "status": "resolved",
                    "evidence_refs": [str(primary_event.get("event_id") or "")],
                },
            )
        )
        if not result.ok:
            raise HTTPException(
                status_code=409,
                detail={
                    "error_code": result.error_code or "DOMAIN_POLICY_DENIED",
                    "message": result.error or "domain resolve denied",
                },
            )
    else:
        store.resolve_case(
            case_id,
            final_label=analysis["final_label"],
            final_confidence=analysis["confidence"],
            resolution_reason=analysis["reason"],
        )
    decision = "confirm" if analysis["final_label"] == edge_label else "correct"
    review_context = build_review_context(correlation)
    append_review_timeline(
        store,
        case_id=case_id,
        entry_type="case_reviewed",
        payload={
            "decision": decision,
            "final_label": analysis["final_label"],
            "final_confidence": analysis["confidence"],
            "resolution_reason": analysis["reason"],
            **review_context,
        },
        agent_role="review",
    )

    if decision == "correct" and not runner_recorded_correction(analysis):
        store.insert_correction(build_correction_record(case, primary_event, analysis))

    tracking_entity = _tracking_entity(primary_event)
    if (
        analysis["confidence"] >= TRACK_ENTITY_CONFIDENCE_THRESHOLD
        and tracking_entity
        and bool(retrieval_handle.get("supports_followup_tracking"))
    ):
        await _dispatch_edge_action(
            case_id=case_id,
            primary_event=primary_event,
            action_type="track_entity",
            payload={"entity": tracking_entity},
        )

    return {
        "case_id": case_id,
        "decision": decision,
        "final_label": analysis["final_label"],
        "final_confidence": analysis["confidence"],
        "reason": analysis["reason"],
        "context": review_context,
    }


@app.get("/api/v1/corrections", response_model=CorrectionListResponse)
async def list_corrections(
    limit: int = Query(default=20, ge=1, le=100),
) -> CorrectionListResponse:
    return CorrectionListResponse(
        records=[CorrectionRecord(**item) for item in store.list_corrections(limit=limit)]
    )


@app.post(
    "/api/v1/cases/{case_id}/human-review/request",
    response_model=HumanReviewResponse,
)
async def request_case_human_review(
    case_id: str,
    request: HumanReviewRequestIn,
) -> HumanReviewResponse:
    if not store.get_case(case_id):
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    if domain_feature_enabled("COMMAND", "true"):
        result = get_domain_commands().execute(
            DomainCommand(
                command_type=COMMAND_REQUEST_HUMAN_REVIEW,
                case_id=case_id,
                actor=request.requested_by,
                role="human",
                runtime="http-human-review",
                payload={
                    "reason": request.reason,
                    "requested_by": request.requested_by,
                },
            )
        )
        if not result.ok:
            raise HTTPException(
                status_code=409,
                detail={
                    "error_code": result.error_code or "DOMAIN_POLICY_DENIED",
                    "message": result.error or "domain review request denied",
                },
            )
        case = result.case_snapshot or result.extras.get("case") or store.get_case(case_id)
    else:
        case = store.mark_case_for_human_review(
            case_id,
            reason=request.reason,
            requested_by=request.requested_by,
        )
    return HumanReviewResponse(
        status="queued",
        case=CaseRecord(**case),
    )


@app.post(
    "/api/v1/cases/{case_id}/human-review",
    response_model=HumanReviewResponse,
)
async def submit_case_human_review(
    case_id: str,
    request: HumanReviewSubmissionIn,
) -> HumanReviewResponse:
    case = store.get_case(case_id)
    if not case:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_NOT_FOUND",
                "message": f"Case `{case_id}` does not exist.",
            },
        )
    events = store.list_case_events(case_id, limit=200)
    if not events:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "CASE_EVENTS_NOT_FOUND",
                "message": f"Case `{case_id}` has no events to review.",
            },
        )

    primary_event_id = case.get("primary_event_id")
    primary_event = next(
        (event for event in events if event.get("event_id") == primary_event_id),
        events[0],
    )
    event_payload = primary_event.get("event", {})
    edge_assessment = event_payload.get("edge_assessment", {})
    initial_evidence_summary = event_payload.get("lightweight_evidence", {})
    retrieved_context_summary = _latest_context_summary(
        timeline=store.list_case_timeline(case_id, limit=200),
        event_id=primary_event["event_id"],
    )
    correction_payload = {
        "record_id": str(uuid4()),
        "case_id": case_id,
        "event_id": primary_event["event_id"],
        "edge_id": primary_event["edge_id"],
        "flow_id": primary_event["flow_id"],
        "edge_label": edge_assessment.get("edge_label", "Unknown"),
        "edge_confidence": edge_assessment.get("edge_confidence"),
        "central_label": request.final_label,
        "central_confidence": request.final_confidence,
        "correction_reason": request.reason,
        "review_notes": request.notes,
        "initial_evidence_summary": initial_evidence_summary,
        "retrieved_context_summary": retrieved_context_summary,
        "model_versions": {
            "review_source": "human",
            "reviewer": request.reviewer,
        },
        "review_status": "human_reviewed",
        "created_at": utc_now_iso(),
    }
    final_status = "dismissed" if _is_dismissal_label(request.final_label) else "resolved"
    timeline_payload = {
        "event_id": primary_event["event_id"],
        "edge_id": primary_event["edge_id"],
        "final_label": request.final_label,
        "reason": request.reason,
        "review_notes": request.notes,
        "reviewer": request.reviewer,
        "review_status": "human_reviewed",
    }
    if domain_feature_enabled("COMMAND", "true"):
        result = get_domain_commands().execute(
            DomainCommand(
                command_type=COMMAND_SUBMIT_HUMAN_REVIEW,
                case_id=case_id,
                actor=request.reviewer,
                role="human",
                runtime="http-human-review",
                payload={
                    "final_label": request.final_label,
                    "final_confidence": request.final_confidence or 1.0,
                    "reason": request.reason,
                    "status": final_status,
                    "correction_payload": correction_payload,
                    "timeline_payload": timeline_payload,
                    "timeline_entry_type": "correction_recorded",
                    "agent_role": "review",
                    "evidence_refs": [primary_event["event_id"]],
                },
            )
        )
        if not result.ok:
            raise HTTPException(
                status_code=409,
                detail={
                    "error_code": result.error_code or "DOMAIN_POLICY_DENIED",
                    "message": result.error or "domain human review denied",
                },
            )
    else:
        store.insert_correction(correction_payload)
        store.resolve_case(
            case_id,
            status=final_status,
            final_label=request.final_label,
            final_confidence=request.final_confidence or 1.0,
            resolution_reason=request.reason,
        )
        store.append_timeline_entry(
            case_id,
            "correction_recorded",
            timeline_payload,
            agent_role="review",
        )
    updated_case = store.get_case(case_id)
    return HumanReviewResponse(
        status="recorded",
        case=CaseRecord(**updated_case),
        correction=CorrectionRecord(**correction_payload),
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

    payload = {
        "scope": "edge",
        "edge_id": edge_id,
        "question": request.question,
        "instructions": request.instructions,
        "report_count": len(reports),
        "reports": [item["report"] for item in reports],
    }
    response_body = await _run_investigation(
        payload, edge_ids=[edge_id], analyzed_report_count=len(reports), scope="edge",
    )
    response_body["edge_id"] = edge_id
    response_body["source_reports"] = _source_refs(reports)
    return AnalysisResponse(**response_body)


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
    payload = {
        "scope": "network",
        "question": request.question,
        "instructions": request.instructions,
        "edge_count": len(report_map),
        "edges": {
            edge_id: [item["report"] for item in reports]
            for edge_id, reports in report_map.items()
        },
    }
    response_body = await _run_investigation(
        payload,
        edge_ids=list(report_map.keys()),
        analyzed_report_count=len(flattened_reports),
        scope="network",
    )
    response_body["source_reports"] = _source_refs(flattened_reports)
    return AnalysisResponse(**response_body)


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    if not llm_client.configured:
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "EXTERNAL_LLM_NOT_CONFIGURED",
                "message": "External LLM is not configured.",
            },
        )

    message = request.message.strip()
    _chat_history.append({"role": "user", "content": message})

    if request.scope == "edge" and request.edge_id:
        reports = store.list_reports(edge_id=request.edge_id, limit=5)
        intel_bundle = {
            "scope": "edge",
            "edge_id": request.edge_id,
            "report_count": len(reports),
            "reports": [_chat_report_summary(item) for item in reports],
        }
    else:
        report_map = store.network_reports(edge_ids=None, max_reports_per_edge=5)
        intel_bundle = {
            "scope": "network",
            "edge_count": len(report_map),
            "edges": {
                edge_id: [_chat_report_summary(item) for item in reports]
                for edge_id, reports in report_map.items()
            },
        }

    payload = {
        "message": message,
        "scope": request.scope,
        "conversation_history": _chat_history[-6:],
        "intel_bundle": intel_bundle,
    }
    result = await get_runner().run("advise", payload)

    reply_text = (result.reason or "").strip()
    if not reply_text:
        reply_text = "No summary returned by the external analyst."

    _chat_history.append({"role": "assistant", "content": reply_text})
    if len(_chat_history) > 50:
        del _chat_history[: len(_chat_history) - 50]

    response_body = to_chat_response(result)
    response_body["reply"] = reply_text
    return ChatResponse(**response_body)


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


async def _run_investigation(
    payload: dict[str, Any], *, edge_ids: list[str], analyzed_report_count: int, scope: str
) -> dict[str, Any]:
    """Run the investigate intent and parse the LLM's final answer as the
    structured analysis contract `{summary, findings, recommended_actions,
    confidence_notes}`. Falls back to a degenerate analysis when the model
    does not return valid JSON (reuses the existing _parse_content rules).
    """
    result = await get_runner().run("investigate", payload)
    result.analysis = llm_client._parse_content(result.reason or "")
    return to_analysis_response(
        result, edge_ids=edge_ids, analyzed_report_count=analyzed_report_count, scope=scope,
    )


def _chat_report_summary(report_record: dict[str, Any]) -> dict[str, Any]:
    report = report_record.get("report")
    report = report if isinstance(report, dict) else {}
    incidents = report.get("incidents") if isinstance(report.get("incidents"), list) else []
    threats = report.get("threats") if isinstance(report.get("threats"), list) else []

    return {
        "report_id": report_record.get("report_id"),
        "edge_id": report_record.get("edge_id"),
        "reported_at": report_record.get("reported_at"),
        "source": report_record.get("source"),
        "summary": _compact_value(report.get("summary")),
        "statistics": _compact_value(report.get("statistics")),
        "metrics": _compact_value(report.get("metrics")),
        "tags": _compact_sequence(report.get("tags"), limit=8),
        "incident_count": len(incidents),
        "incidents": [_compact_incident(item) for item in incidents[:3] if isinstance(item, dict)],
        "threat_count": len(threats),
        "threats": [_compact_threat(item) for item in threats[:6] if isinstance(item, dict)],
    }


def _compact_incident(item: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "incident_id",
        "headline",
        "final_label",
        "risk_level",
        "supporting_threat_count",
        "rationale",
        "primary_five_tuples",
    )
    compact = {key: _compact_value(item.get(key)) for key in keys if key in item}
    if isinstance(compact.get("primary_five_tuples"), list):
        compact["primary_five_tuples"] = compact["primary_five_tuples"][:3]
    return compact


def _compact_threat(item: dict[str, Any]) -> dict[str, Any]:
    compact = {
        key: _compact_value(item.get(key))
        for key in (
            "threat_id",
            "id",
            "title",
            "category",
            "severity",
            "confidence",
            "summary",
            "description",
        )
        if key in item
    }
    evidence = item.get("evidence")
    if isinstance(evidence, dict):
        five_tuple = evidence.get("five_tuple")
        edge_classification = evidence.get("edge_classification")
        if isinstance(five_tuple, dict):
            compact["five_tuple"] = _compact_value(five_tuple)
        if isinstance(edge_classification, dict):
            compact["edge_classification"] = {
                key: _compact_value(edge_classification.get(key))
                for key in ("final_label", "confidence", "model", "parse_status")
                if key in edge_classification
            }
    return compact


def _compact_sequence(value: Any, *, limit: int) -> list[Any]:
    if not isinstance(value, list):
        return []
    return [_compact_value(item) for item in value[:limit]]


def _compact_value(value: Any) -> Any:
    if isinstance(value, str):
        return value[:500]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_compact_value(item) for item in value[:8]]
    if isinstance(value, dict):
        return {
            str(key): _compact_value(item)
            for key, item in list(value.items())[:12]
        }
    return str(value)[:500]


def _latest_review_entry(timeline: list[dict[str, Any]]) -> dict[str, Any]:
    for item in reversed(timeline):
        entry_type = item.get("entry_type")
        payload = item.get("payload")
        if entry_type == "case_reviewed" and isinstance(payload, dict):
            return payload
        if entry_type == "context_requested" and isinstance(payload, dict):
            return {"decision": "request_more_context", **payload}
    return {}


async def _adjudicate_with_runner(
    *,
    case_id: str,
    bundle: CaseViewBundle,
    edge_label: str,
    edge_confidence: Any,
) -> dict[str, Any]:
    # review 路径只消费结构化 CaseViewBundle（spec Task 3）。
    # 不再裸传全量 events，避免长上下文堆叠与隐式 prompt 拼接顺序依赖。
    payload = bundle.to_dict()
    result = await get_runner().run("adjudicate", payload, case_id=case_id)
    return extract_adjudication(
        result=result,
        edge_label=edge_label,
        edge_confidence=edge_confidence,
        correlation=bundle.correlation_summary,
    )


async def _request_more_context(
    *,
    case_id: str,
    primary_event: dict[str, Any],
    evidence_id: str,
    available_levels: list[str],
    reason: str,
) -> dict[str, Any]:
    level = available_levels[0]
    context = await edge_client.request_context(
        edge_id=primary_event["edge_id"],
        event_id=primary_event["event_id"],
        evidence_id=evidence_id,
        level=level,
    )
    append_review_timeline(
        store,
        case_id=case_id,
        entry_type="context_requested",
        payload={
            "reason": reason,
            "edge_id": primary_event["edge_id"],
            "event_id": primary_event["event_id"],
            "evidence_id": evidence_id,
            "level": level,
            "response": context,
        },
        agent_role="review",
    )
    return context


async def _dispatch_edge_action(
    *,
    case_id: str,
    primary_event: dict[str, Any],
    action_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    response = await edge_client.dispatch_action(
        edge_id=primary_event["edge_id"],
        action_type=action_type,
        case_id=case_id,
        event_id=primary_event["event_id"],
        payload=payload,
    )
    append_review_timeline(
        store,
        case_id=case_id,
        entry_type="edge_action_dispatched",
        payload={
            "action_type": action_type,
            "edge_id": primary_event["edge_id"],
            "event_id": primary_event["event_id"],
            "response": response,
        },
        agent_role="action",
    )
    _record_action_dispatch(
        case_id=case_id,
        primary_event=primary_event,
        action_type=action_type,
        payload=payload,
        response=response,
    )
    return response


def _record_action_dispatch(
    *,
    case_id: str,
    primary_event: dict[str, Any],
    action_type: str,
    payload: dict[str, Any],
    response: dict[str, Any],
) -> None:
    recorder = getattr(store, "record_action_dispatch", None)
    if not callable(recorder):
        return
    try:
        recorder(
            case_id=case_id,
            edge_id=primary_event.get("edge_id", ""),
            event_id=primary_event.get("event_id"),
            action_type=action_type,
            payload=payload or {},
            response=response,
            runtime=REVIEW_RUNTIME_NAME,
        )
    except Exception:
        logger.debug("case action dispatch recording failed", exc_info=True)


def _should_request_context(
    *,
    edge_label: str,
    event_payload: dict[str, Any],
) -> bool:
    if edge_label.strip().lower() in LOW_SIGNAL_LABELS:
        return True
    lightweight = event_payload.get("lightweight_evidence", {})
    return _is_evidence_thin(lightweight)


def _context_request_is_pending(
    *,
    case_id: str,
    event_id: str,
    evidence_id: str,
) -> bool:
    store_check = getattr(store, "has_pending_context_request", None)
    if callable(store_check):
        try:
            return bool(
                store_check(
                    case_id,
                    event_id=event_id,
                    evidence_id=evidence_id,
                )
            )
        except Exception:
            return False

    timeline_provider = getattr(store, "list_case_timeline", None)
    if not callable(timeline_provider):
        return False

    try:
        timeline = timeline_provider(case_id, limit=200)
    except TypeError:
        timeline = timeline_provider(case_id)
    except Exception:
        return False
    if not isinstance(timeline, list):
        return False

    latest_matching_request_index: int | None = None
    for index, entry in enumerate(timeline):
        if not isinstance(entry, dict):
            continue
        if entry.get("entry_type") != "context_requested":
            continue
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue
        if payload.get("event_id") == event_id and payload.get("evidence_id") == evidence_id:
            latest_matching_request_index = index

    if latest_matching_request_index is None:
        return False

    for entry in timeline[latest_matching_request_index + 1 :]:
        if not isinstance(entry, dict):
            continue
        entry_type = entry.get("entry_type")
        if entry_type in {"event_ingested", "context_received", "context_attached"}:
            return False
    return True


def _is_evidence_thin(lightweight_evidence: Any) -> bool:
    if not isinstance(lightweight_evidence, dict):
        return True
    if not lightweight_evidence:
        return True
    signal_count = 0
    for value in lightweight_evidence.values():
        if isinstance(value, (list, tuple, set)):
            signal_count += len(value)
        elif isinstance(value, dict):
            signal_count += len(value)
        elif value not in (None, "", False):
            signal_count += 1
    return signal_count < 2


def _tracking_entity(primary_event: dict[str, Any]) -> str | None:
    flow_summary = primary_event.get("event", {}).get("flow_summary", {})
    if not isinstance(flow_summary, dict):
        return None
    for key in ("dst_ip", "src_ip", "dst_host", "src_host"):
        value = flow_summary.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _normalize_levels(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    levels: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            levels.append(item.strip())
    return levels




def _latest_context_summary(timeline: list[dict[str, Any]], *, event_id: str) -> dict[str, Any]:
    for item in reversed(timeline):
        if item.get("entry_type") not in {"context_attached", "context_requested"}:
            continue
        payload = item.get("payload")
        if not isinstance(payload, dict):
            continue
        if payload.get("event_id") != event_id:
            continue
        context = payload.get("context")
        if isinstance(context, dict):
            return {
                "level": payload.get("level"),
                **context,
            }
        response = payload.get("response")
        if isinstance(response, dict):
            return {
                "level": payload.get("level"),
                **response,
            }
    return {}


def _is_dismissal_label(label: str) -> bool:
    return label.strip().lower() in {"benign", "false_positive", "false-positive", "normal", "dismissed"}


def _render_prometheus_metrics(summary: dict[str, Any]) -> str:
    lines = [
        "# HELP central_agent_case_total Cases by status.",
        "# TYPE central_agent_case_total gauge",
    ]
    for status, count in sorted(summary.get("case_count_by_status", {}).items()):
        lines.append(f'central_agent_case_total{{status="{status}"}} {count}')

    lines.extend(
        [
            "# HELP central_agent_timeline_event_total Timeline events by agent role and entry type.",
            "# TYPE central_agent_timeline_event_total counter",
        ]
    )
    by_role = summary.get("timeline_event_count_by_role_and_type", {})
    if isinstance(by_role, dict):
        for role, entries in sorted(by_role.items()):
            if not isinstance(entries, dict):
                continue
            for entry_type, count in sorted(entries.items()):
                lines.append(
                    "central_agent_timeline_event_total"
                    f'{{agent_role="{role}",entry_type="{entry_type}"}} {count}'
                )

    lines.extend(
        [
            "# HELP central_agent_action_total Case actions by status.",
            "# TYPE central_agent_action_total gauge",
        ]
    )
    for status, count in sorted(summary.get("action_count_by_status", {}).items()):
        lines.append(f'central_agent_action_total{{status="{status}"}} {count}')

    latency = summary.get("review_decision_latency_ms_avg")
    if latency is not None:
        lines.extend(
            [
                "# HELP central_agent_review_decision_latency_ms_avg Average first-event-to-review latency.",
                "# TYPE central_agent_review_decision_latency_ms_avg gauge",
                f"central_agent_review_decision_latency_ms_avg {latency}",
            ]
        )

    lines.extend(
        [
            "# HELP central_agent_action_failure_rate Failed or expired action ratio.",
            "# TYPE central_agent_action_failure_rate gauge",
            f"central_agent_action_failure_rate {summary.get('action_failure_rate', 0.0)}",
        ]
    )
    return "\n".join(lines) + "\n"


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
