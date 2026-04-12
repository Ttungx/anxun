# Edge Central Agent Collaboration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a case-driven `edge-agent <-> central-agent` collaboration loop with event packages, context retrieval, correction records, cross-edge correlation, and operator visibility, while leaving training execution deferred.

**Architecture:** Keep the current FastAPI services and SQLite archive, but add a new case/event layer in `central-agent`, plus an evidence cache and controlled retrieval endpoints in `edge-agent`. Preserve the existing lightweight detection path and report browsing flow while layering in case review, multi-round investigation, and console visibility.

**Tech Stack:** Python 3.10, FastAPI, Pydantic v2, SQLite, `httpx`, `requests`, React 18, TypeScript, Vitest, `unittest`, `pytest`

---

## File Structure

### Central agent

- Modify: `central-agent/app/models.py`
  - Add `EventPackageIn`, `CaseRecord`, `CorrectionRecord`, `ContextRequestIn`, `EdgeActionIn`, and response models while keeping legacy `EdgeReportIn` compatibility.
- Modify: `central-agent/app/storage.py`
  - Extend SQLite persistence with `cases`, `case_events`, `case_timeline`, `corrections`, and `edge_actions` tables.
- Create: `central-agent/app/review_loop.py`
  - Hold case assembly, triage, simple correlation, correction writing, and action planning logic.
- Create: `central-agent/app/edge_client.py`
  - Encapsulate calls from central to edge retrieval/action APIs.
- Modify: `central-agent/app/main.py`
  - Add `/api/v1/events`, `/api/v1/cases`, `/api/v1/cases/{case_id}`, `/api/v1/cases/{case_id}/review`, `/api/v1/cases/{case_id}/actions`, `/api/v1/corrections`, and a correlation summary endpoint.
- Test: `central-agent/tests/test_case_store.py`
- Test: `central-agent/tests/test_review_loop.py`
- Modify: `central-agent/tests/test_central_agent_api.py`
- Modify: `central-agent/tests/test_contract_governance.py`

### Edge agent

- Modify: `edge-agent/app/report_mapper.py`
  - Replace the current archive-only mapper with an event-package builder that emits identity, flow summary, edge assessment, evidence, local context, and retrieval handle.
- Create: `edge-agent/app/evidence_cache.py`
  - Manage TTL-scoped summary/evidence/raw-window cache entries keyed by `event_id` and `evidence_id`.
- Modify: `edge-agent/app/central_reporter.py`
  - Send event packages to `POST /api/v1/events` and return case-aware reporting status.
- Modify: `edge-agent/app/main.py`
  - Save evidence cache entries during the detection pipeline and expose retrieval/action endpoints for central.
- Test: `edge-agent/tests/test_report_mapper.py`
- Create: `edge-agent/tests/test_evidence_cache.py`
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
- Modify: `edge-agent/tests/test_central_reporter.py`

### Console

- Modify: `console/backend/app/central_client.py`
  - Add case listing, case detail, correction listing, and case review trigger adapters.
- Modify: `console/backend/app/main.py`
  - Proxy new central case endpoints to the frontend.
- Modify: `console/backend/tests/test_control_plane.py`
  - Cover new case and correction proxy paths.
- Modify: `console/frontend/src/types/api.ts`
  - Add `CaseSummary`, `CaseDetail`, `CorrectionRecord`, and review/action view models.
- Modify: `console/frontend/src/api/client.ts`
  - Add fetchers for cases, case detail, case review, and corrections.
- Modify: `console/frontend/src/App.tsx`
  - Load cases and review status into the existing control plane flow.
- Create: `console/frontend/src/components/CaseReviewPanel.tsx`
  - Show case state, edge decision vs central decision, review timeline, and pending action state.
- Modify: `console/frontend/src/App.test.tsx`
  - Cover case board rendering and review refresh.

### Documentation

- Modify: `docs/design-docs/architecture.md`
- Modify: `docs/references/api_specs.md`
- Modify: `docs/references/deployment.md`
- Modify: `docs/exec-plans/active-plan.md`

## Task 1: Build Central Case And Correction Storage

**Files:**
- Modify: `central-agent/app/models.py`
- Modify: `central-agent/app/storage.py`
- Test: `central-agent/tests/test_case_store.py`
- Modify: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Write the failing storage tests**

```python
import tempfile
import unittest
from pathlib import Path

from app.storage import ReportStore


class CaseStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central-agent.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_insert_event_creates_case_and_latest_timeline_entry(self):
        event = {
            "event_id": "event-001",
            "edge_id": "edge-a",
            "flow_id": "flow-001",
            "session_id": "session-001",
            "reported_at": "2026-04-12T08:00:00Z",
            "event": {
                "identity": {"event_id": "event-001", "edge_id": "edge-a", "flow_id": "flow-001"},
                "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.76},
                "retrieval_handle": {"evidence_id": "evidence-001", "available_levels": ["summary_plus"]},
            },
        }

        created = self.store.insert_event(event)
        case = self.store.get_case(created["case_id"])
        timeline = self.store.list_case_timeline(created["case_id"])

        self.assertEqual(case["status"], "new")
        self.assertEqual(case["edge_ids"], ["edge-a"])
        self.assertEqual(timeline[-1]["entry_type"], "event_ingested")

    def test_insert_correction_persists_edge_and_central_decisions(self):
        case_id = self.store.create_case(edge_ids=["edge-a"], primary_event_id="event-001")
        self.store.insert_correction(
            {
                "record_id": "corr-001",
                "case_id": case_id,
                "event_id": "event-001",
                "edge_id": "edge-a",
                "flow_id": "flow-001",
                "edge_label": "Botnet",
                "edge_confidence": 0.76,
                "central_label": "C2",
                "central_confidence": 0.92,
                "correction_reason": "Cross-edge evidence contradicts edge-only label.",
                "initial_evidence_summary": {"edge_label": "Botnet"},
                "retrieved_context_summary": {"peer_edges": ["edge-b"]},
                "model_versions": {"edge": "edge-v1", "central": "central-v2"},
                "review_status": "confirmed",
                "created_at": "2026-04-12T08:05:00Z",
            }
        )

        corrections = self.store.list_corrections(limit=10)
        self.assertEqual(corrections[0]["central_label"], "C2")
        self.assertEqual(corrections[0]["review_status"], "confirmed")
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `rtk pytest central-agent/tests/test_case_store.py -q`

Expected: FAIL with `AttributeError` for missing case/correction methods or `sqlite3.OperationalError` for missing tables.

- [ ] **Step 3: Add the new models and SQLite tables**

```python
# central-agent/app/models.py
class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: dict[str, Any]
    flow_summary: dict[str, Any] = Field(default_factory=dict)
    edge_assessment: dict[str, Any] = Field(default_factory=dict)
    lightweight_evidence: dict[str, Any] = Field(default_factory=dict)
    local_context: dict[str, Any] = Field(default_factory=dict)
    retrieval_handle: dict[str, Any] = Field(default_factory=dict)


class EventPackageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(..., min_length=1, max_length=128)
    event_id: str = Field(..., min_length=1, max_length=128)
    flow_id: str = Field(..., min_length=1, max_length=128)
    session_id: str = Field(..., min_length=1, max_length=128)
    source: str = Field(default="edge-agent", max_length=128)
    reported_at: datetime | None = None
    event: EventEnvelope


class CorrectionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    case_id: str
    event_id: str
    edge_id: str
    flow_id: str
    edge_label: str
    edge_confidence: float | None = None
    central_label: str
    central_confidence: float | None = None
    correction_reason: str
    initial_evidence_summary: dict[str, Any] = Field(default_factory=dict)
    retrieved_context_summary: dict[str, Any] = Field(default_factory=dict)
    model_versions: dict[str, Any] = Field(default_factory=dict)
    review_status: str = Field(default="confirmed")
    created_at: str = Field(default_factory=utc_now_iso)


class EventStoredResponse(BaseModel):
    status: str
    event_id: str
    case_id: str
    edge_id: str
    reported_at: str
    received_at: str


class CaseSummary(BaseModel):
    case_id: str
    status: str
    priority: str
    edge_ids: list[str] = Field(default_factory=list)
    final_label: str | None = None
    final_confidence: float | None = None


class CaseListResponse(BaseModel):
    cases: list[CaseSummary]


class CaseReviewResponse(BaseModel):
    case_id: str
    decision: str
    final_label: str | None = None
    context: dict[str, Any] | None = None


class CorrectionListResponse(BaseModel):
    records: list[CorrectionRecord]
```

```python
# central-agent/app/storage.py
from uuid import uuid4

from .models import utc_now_iso

connection.execute(
    """
    CREATE TABLE IF NOT EXISTS cases (
        case_id TEXT PRIMARY KEY,
        primary_event_id TEXT NOT NULL,
        status TEXT NOT NULL,
        priority TEXT NOT NULL,
        edge_ids_json TEXT NOT NULL,
        opened_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        final_label TEXT,
        final_confidence REAL,
        resolution_reason TEXT
    )
    """
)
connection.execute(
    """
    CREATE TABLE IF NOT EXISTS case_events (
        event_id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        edge_id TEXT NOT NULL,
        flow_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        source TEXT,
        reported_at TEXT NOT NULL,
        received_at TEXT NOT NULL,
        event_json TEXT NOT NULL
    )
    """
)
connection.execute(
    """
    CREATE TABLE IF NOT EXISTS case_timeline (
        timeline_id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        entry_type TEXT NOT NULL,
        created_at TEXT NOT NULL,
        payload_json TEXT NOT NULL
    )
    """
)
connection.execute(
    """
    CREATE TABLE IF NOT EXISTS corrections (
        record_id TEXT PRIMARY KEY,
        case_id TEXT NOT NULL,
        event_id TEXT NOT NULL,
        edge_id TEXT NOT NULL,
        flow_id TEXT NOT NULL,
        edge_label TEXT NOT NULL,
        edge_confidence REAL,
        central_label TEXT NOT NULL,
        central_confidence REAL,
        correction_reason TEXT NOT NULL,
        initial_evidence_summary_json TEXT NOT NULL,
        retrieved_context_summary_json TEXT NOT NULL,
        model_versions_json TEXT NOT NULL,
        review_status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """
)

def create_case(self, *, edge_ids: list[str], primary_event_id: str) -> str:
    case_id = str(uuid4())
    now = utc_now_iso()
    with self._lock, self._connect() as connection:
        connection.execute(
            """
            INSERT INTO cases(case_id, primary_event_id, status, priority, edge_ids_json, opened_at, updated_at)
            VALUES (?, ?, 'new', 'medium', ?, ?, ?)
            """,
            (case_id, primary_event_id, json.dumps(edge_ids), now, now),
        )
        connection.commit()
    return case_id
```

- [ ] **Step 4: Run the central storage tests**

Run: `rtk pytest central-agent/tests/test_case_store.py central-agent/tests/test_contract_governance.py -q`

Expected: PASS with `2 passed` or higher, and no regression in contract governance.

- [ ] **Step 5: Commit the storage foundation**

```bash
git add central-agent/app/models.py central-agent/app/storage.py central-agent/tests/test_case_store.py central-agent/tests/test_contract_governance.py
git commit -m "feat: add central case and correction storage"
```

## Task 2: Add Central Review Loop, Case APIs, And Correlation Summary

**Files:**
- Create: `central-agent/app/review_loop.py`
- Create: `central-agent/app/edge_client.py`
- Modify: `central-agent/app/storage.py`
- Modify: `central-agent/app/main.py`
- Modify: `central-agent/tests/test_central_agent_api.py`
- Test: `central-agent/tests/test_review_loop.py`

- [ ] **Step 1: Write failing review-loop and API tests**

```python
import unittest
from unittest.mock import AsyncMock

from app.review_loop import ReviewLoop


class FakeStore:
    def __init__(self, event_edge_label: str, available_levels: list[str]):
        self.corrections: list[dict] = []
        self._case = {"case_id": "case-001", "status": "investigating"}
        self._events = [
            {
                "event_id": "event-001",
                "edge_id": "edge-a",
                "event": {
                    "edge_assessment": {"edge_label": event_edge_label, "edge_confidence": 0.76},
                    "retrieval_handle": {"evidence_id": "evidence-001", "available_levels": available_levels},
                },
            }
        ]

    def get_case(self, case_id: str) -> dict:
        return self._case

    def list_case_events(self, case_id: str) -> list[dict]:
        return self._events

    def build_correlation_summary(self, case_id: str) -> dict:
        return {"peer_edges": ["edge-b"]}

    def append_timeline_entry(self, case_id: str, entry_type: str, payload: dict) -> None:
        return None

    def resolve_case(self, case_id: str, *, final_label: str, final_confidence: float, resolution_reason: str) -> None:
        self._case.update(
            {
                "final_label": final_label,
                "final_confidence": final_confidence,
                "resolution_reason": resolution_reason,
            }
        )

    def insert_correction(self, record: dict) -> None:
        self.corrections.append(record)


class ReviewLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_requests_more_context_when_evidence_is_thin(self):
        store = FakeStore(event_edge_label="Unknown", available_levels=["summary_plus", "correlated_flows"])
        edge_client = AsyncMock()
        loop = ReviewLoop(store=store, llm_client=AsyncMock(), edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "request_more_context")
        edge_client.request_context.assert_awaited_once()

    async def test_review_writes_correction_when_central_changes_label(self):
        store = FakeStore(event_edge_label="Botnet", available_levels=["summary_plus"])
        llm_client = AsyncMock(
            return_value={
                "final_label": "C2",
                "confidence": 0.91,
                "reason": "Repeated beaconing across two edges.",
                "requires_more_context": False,
            }
        )
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=AsyncMock())

        result = await loop.review_case("case-002")

        self.assertEqual(result["decision"], "correct")
        self.assertEqual(store.corrections[-1]["central_label"], "C2")
```

```python
async def test_create_event_and_review_case_round_trip(self):
    payload = {
        "edge_id": "edge1",
        "event_id": "event-100",
        "flow_id": "flow-100",
        "session_id": "session-100",
        "source": "edge-agent",
        "event": {
            "identity": {
                "event_id": "event-100",
                "edge_id": "edge1",
                "flow_id": "flow-100",
                "session_id": "session-100",
            },
            "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.88},
            "retrieval_handle": {"evidence_id": "evidence-100", "available_levels": ["summary_plus"]},
        },
    }
    created = await self.main.create_event(self.main.EventPackageIn(**payload))
    reviewed = await self.main.review_case(created.case_id)
    listed = await self.main.list_cases(limit=10)

    self.assertEqual(created.edge_id, "edge1")
    self.assertEqual(reviewed.case_id, created.case_id)
    self.assertGreaterEqual(len(listed.cases), 1)
```

- [ ] **Step 2: Run the new review tests**

Run: `rtk pytest central-agent/tests/test_review_loop.py central-agent/tests/test_central_agent_api.py -q`

Expected: FAIL with `ModuleNotFoundError: No module named 'app.review_loop'` and missing `/api/v1/events` handlers.

- [ ] **Step 3: Implement the review loop, edge client, and case endpoints**

```python
# central-agent/app/review_loop.py
from uuid import uuid4

from .models import utc_now_iso

def build_correction_record(case: dict[str, Any], primary_event: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
    return {
        "record_id": str(uuid4()),
        "case_id": case["case_id"],
        "event_id": primary_event["event_id"],
        "edge_id": primary_event["edge_id"],
        "flow_id": primary_event["event"]["identity"]["flow_id"],
        "edge_label": primary_event["event"]["edge_assessment"].get("edge_label", "Unknown"),
        "edge_confidence": primary_event["event"]["edge_assessment"].get("edge_confidence"),
        "central_label": analysis["final_label"],
        "central_confidence": analysis["confidence"],
        "correction_reason": analysis["reason"],
        "initial_evidence_summary": primary_event["event"]["lightweight_evidence"],
        "retrieved_context_summary": analysis.get("retrieved_context_summary", {}),
        "model_versions": analysis.get("model_versions", {}),
        "review_status": "confirmed",
        "created_at": utc_now_iso(),
    }


class ReviewLoop:
    def __init__(self, store: ReportStore, llm_client: ExternalLLMClient, edge_client: EdgeClient) -> None:
        self.store = store
        self.llm_client = llm_client
        self.edge_client = edge_client

    async def review_case(self, case_id: str) -> dict[str, Any]:
        case = self.store.get_case(case_id)
        events = self.store.list_case_events(case_id)
        correlation = self.store.build_correlation_summary(case_id)
        primary_event = events[0]
        available_levels = primary_event["event"]["retrieval_handle"].get("available_levels", [])

        if primary_event["event"]["edge_assessment"].get("edge_label") in {"Unknown", "Other"} and available_levels:
            context = await self.edge_client.request_context(
                edge_id=primary_event["edge_id"],
                event_id=primary_event["event_id"],
                evidence_id=primary_event["event"]["retrieval_handle"]["evidence_id"],
                level=available_levels[0],
            )
            self.store.append_timeline_entry(case_id, "context_requested", context)
            return {"case_id": case_id, "decision": "request_more_context", "context": context}

        llm_result = await self.llm_client.analyze(
            scope="case",
            question="Review this case, confirm or correct the edge label, and summarize impact.",
            intel_bundle={"case": case, "events": [event["event"] for event in events], "correlation": correlation},
        )
        final_label = llm_result["analysis"]["final_label"]
        edge_label = primary_event["event"]["edge_assessment"].get("edge_label")
        decision = "confirm" if final_label == edge_label else "correct"
        self.store.resolve_case(case_id, final_label=final_label, final_confidence=llm_result["analysis"]["confidence"], resolution_reason=llm_result["analysis"]["reason"])
        if decision == "correct":
            self.store.insert_correction(build_correction_record(case, primary_event, llm_result["analysis"]))
        return {"case_id": case_id, "decision": decision, "final_label": final_label}
```

```python
# central-agent/app/edge_client.py
class EdgeClient:
    def __init__(self, timeout_seconds: float = 10.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def request_context(self, *, edge_id: str, event_id: str, evidence_id: str, level: str) -> dict[str, Any]:
        url = f"http://{edge_id}:8002/api/v1/events/{event_id}/context"
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.get(url, params={"evidence_id": evidence_id, "level": level})
        response.raise_for_status()
        return response.json()
```

```python
# central-agent/app/storage.py
def build_correlation_summary(self, case_id: str) -> dict[str, Any]:
    events = self.list_case_events(case_id)
    edge_ids = sorted({event["edge_id"] for event in events})
    labels = [event["event"]["edge_assessment"].get("edge_label") for event in events]
    return {"edge_count": len(edge_ids), "edge_ids": edge_ids, "labels": labels}


def resolve_case(self, case_id: str, *, final_label: str, final_confidence: float, resolution_reason: str) -> None:
    with self._lock, self._connect() as connection:
        connection.execute(
            """
            UPDATE cases
            SET status = 'resolved',
                final_label = ?,
                final_confidence = ?,
                resolution_reason = ?,
                updated_at = ?
            WHERE case_id = ?
            """,
            (final_label, final_confidence, resolution_reason, utc_now_iso(), case_id),
        )
        connection.commit()
```

```python
# central-agent/app/main.py
@app.post("/api/v1/events", response_model=EventStoredResponse, status_code=201)
async def create_event(request: EventPackageIn) -> EventStoredResponse:
    record = request.to_record()
    stored = store.insert_event(record)
    return EventStoredResponse(**stored)


@app.get("/api/v1/cases", response_model=CaseListResponse)
async def list_cases(limit: int = Query(default=20, ge=1, le=100)) -> CaseListResponse:
    return CaseListResponse(cases=[CaseSummary(**item) for item in store.list_cases(limit=limit)])


@app.post("/api/v1/cases/{case_id}/review", response_model=CaseReviewResponse)
async def review_case(case_id: str) -> CaseReviewResponse:
    result = await review_loop.review_case(case_id)
    return CaseReviewResponse(**result)


@app.get("/api/v1/corrections", response_model=CorrectionListResponse)
async def list_corrections(limit: int = Query(default=20, ge=1, le=100)) -> CorrectionListResponse:
    return CorrectionListResponse(records=[CorrectionRecord(**item) for item in store.list_corrections(limit=limit)])
```

- [ ] **Step 4: Run the central review-loop tests**

Run: `rtk pytest central-agent/tests/test_review_loop.py central-agent/tests/test_central_agent_api.py -q`

Expected: PASS with the new event/case/review flow covered; legacy report endpoints still pass.

- [ ] **Step 5: Commit the central review layer**

```bash
git add central-agent/app/review_loop.py central-agent/app/edge_client.py central-agent/app/main.py central-agent/tests/test_review_loop.py central-agent/tests/test_central_agent_api.py
git commit -m "feat: add central case review loop"
```

## Task 3: Upgrade Edge Reporting To Event Packages

**Files:**
- Modify: `edge-agent/app/report_mapper.py`
- Modify: `edge-agent/app/central_reporter.py`
- Modify: `edge-agent/tests/test_report_mapper.py`
- Modify: `edge-agent/tests/test_central_reporter.py`

- [ ] **Step 1: Write failing event-package mapper tests**

```python
def test_build_event_package_includes_identity_evidence_and_retrieval_handle(self):
    result = {
        "meta": {"timestamp": "2026-04-12T09:00:00Z", "agent_version": "edge-agent-v1"},
        "threats": [
            {
                "classification": {"primary_label": "Botnet", "secondary_label": "C2 Beaconing", "confidence": 0.88},
                "flow_metadata": {"packet_count": 6, "byte_count": 2048},
                "token_info": {"top_tokens": ["dns", "txt"], "protocol_anomalies": ["beaconing"]},
                "five_tuple": {"src_ip": "10.0.0.5", "dst_ip": "8.8.8.8", "src_port": 50000, "dst_port": 443, "protocol": "TCP"},
            }
        ],
    }
    package = build_event_package(
        result=result,
        edge_id="edge1",
        event_id="event-001",
        flow_id="flow-001",
        session_id="session-001",
        evidence_id="evidence-001",
        available_levels=["summary_plus", "evidence_plus"],
    )

    self.assertEqual(package["event_id"], "event-001")
    self.assertEqual(package["event"]["identity"]["flow_id"], "flow-001")
    self.assertEqual(package["event"]["edge_assessment"]["edge_label"], "Botnet")
    self.assertEqual(package["event"]["retrieval_handle"]["evidence_id"], "evidence-001")
    self.assertIn("summary_plus", package["event"]["retrieval_handle"]["available_levels"])
```

```python
async def test_report_posts_event_package_to_events_endpoint(self):
    payload = {"event_id": "event-001", "edge_id": "edge1", "event": {}}
    reporter = CentralReporter(base_url="http://central-agent:8003", timeout_seconds=5.0)
    result = await reporter.report_event(payload)
    self.assertEqual(result["status"], "stored")
    post_mock.assert_awaited_once_with("http://central-agent:8003/api/v1/events", json=payload)
```

- [ ] **Step 2: Run the edge mapper tests**

Run: `rtk pytest edge-agent/tests/test_report_mapper.py edge-agent/tests/test_central_reporter.py -q`

Expected: FAIL because `build_event_package` and `report_event()` do not exist yet.

- [ ] **Step 3: Implement the event package mapper and reporter**

```python
# edge-agent/app/report_mapper.py
def build_event_package(
    result: dict[str, Any],
    *,
    edge_id: str,
    event_id: str,
    flow_id: str,
    session_id: str,
    evidence_id: str,
    available_levels: list[str],
) -> dict[str, Any]:
    threat = (result.get("threats") or [{}])[0]
    classification = dict(threat.get("classification") or {})
    flow_metadata = dict(threat.get("flow_metadata") or {})
    token_info = dict(threat.get("token_info") or {})
    five_tuple = dict(threat.get("five_tuple") or {})
    return {
        "edge_id": edge_id,
        "event_id": event_id,
        "flow_id": flow_id,
        "session_id": session_id,
        "source": "edge-agent",
        "reported_at": result.get("meta", {}).get("timestamp"),
        "event": {
            "identity": {
                "event_id": event_id,
                "edge_id": edge_id,
                "flow_id": flow_id,
                "session_id": session_id,
            },
            "flow_summary": {
                **five_tuple,
                "packet_count": flow_metadata.get("packet_count"),
                "byte_count": flow_metadata.get("byte_count"),
            },
            "edge_assessment": {
                "edge_label": classification.get("primary_label", "Unknown"),
                "edge_confidence": classification.get("confidence"),
                "llm_label": classification.get("secondary_label") or classification.get("primary_label"),
                "model_versions": {"edge_agent": result.get("meta", {}).get("agent_version", "1.0.0")},
            },
            "lightweight_evidence": {
                "key_tokens": token_info.get("top_tokens", []),
                "protocol_anomalies": token_info.get("protocol_anomalies", []),
                "statistical_features": flow_metadata,
            },
            "local_context": {
                "similar_event_count": 1,
                "is_first_seen": True,
                "impacted_host_count": 1,
            },
            "retrieval_handle": {
                "evidence_id": evidence_id,
                "available_levels": available_levels,
                "cache_ttl_seconds": 900,
                "max_raw_window_seconds": 10,
                "supports_correlated_flows": True,
            },
        },
    }
```

```python
# edge-agent/app/central_reporter.py
async def report_event(self, payload: dict[str, Any]) -> dict[str, Any]:
    if not self.base_url:
        return {"status": "disabled", "message": "CENTRAL_AGENT_URL is empty; skipping upload."}

    url = f"{self.base_url}/api/v1/events"
    async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
        response = await client.post(url, json=payload)
    response.raise_for_status()
    body = response.json()
    return {
        "status": body.get("status", "stored"),
        "event_id": body.get("event_id"),
        "case_id": body.get("case_id"),
        "edge_id": body.get("edge_id"),
        "reported_at": body.get("reported_at"),
        "received_at": body.get("received_at"),
    }
```

- [ ] **Step 4: Run the edge mapper and reporter tests**

Run: `rtk pytest edge-agent/tests/test_report_mapper.py edge-agent/tests/test_central_reporter.py -q`

Expected: PASS with the new `/api/v1/events` contract covered.

- [ ] **Step 5: Commit the event-package upgrade**

```bash
git add edge-agent/app/report_mapper.py edge-agent/app/central_reporter.py edge-agent/tests/test_report_mapper.py edge-agent/tests/test_central_reporter.py
git commit -m "feat: upgrade edge reporting to event packages"
```

## Task 4: Add Edge Evidence Cache And Retrieval/Action APIs

**Files:**
- Create: `edge-agent/app/evidence_cache.py`
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_evidence_cache.py`
- Modify: `edge-agent/tests/test_pipeline_reporting.py`

- [ ] **Step 1: Write failing cache and retrieval tests**

```python
from app.evidence_cache import EvidenceCache


def test_cache_put_and_fetch_summary_plus():
    cache = EvidenceCache(default_ttl_seconds=60)
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={"headline": "beaconing"},
        evidence={"tokens": ["dns", "txt"]},
        correlated_flows=[{"flow_id": "flow-002"}],
        raw_window={"window_seconds": 5, "snippet": "GET /health"},
    )

    payload = cache.get("event-001", "evidence-001", level="summary_plus")
    assert payload["summary"]["headline"] == "beaconing"
    assert "raw_window" not in payload
```

```python
async def test_edge_context_endpoint_returns_correlated_flows(self):
    main.evidence_cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={"headline": "beaconing"},
        evidence={"tokens": ["dns"]},
        correlated_flows=[{"flow_id": "flow-002"}],
        raw_window={"window_seconds": 5, "snippet": "GET /health"},
    )

    response = await main.get_event_context("event-001", "correlated_flows", "evidence-001")
    self.assertEqual(response["level"], "correlated_flows")
    self.assertEqual(response["payload"]["correlated_flows"][0]["flow_id"], "flow-002")
```

- [ ] **Step 2: Run the edge retrieval tests**

Run: `rtk pytest edge-agent/tests/test_evidence_cache.py edge-agent/tests/test_pipeline_reporting.py -q`

Expected: FAIL because `EvidenceCache` and retrieval endpoints are missing.

- [ ] **Step 3: Implement cache storage and edge retrieval/action endpoints**

```python
# edge-agent/app/evidence_cache.py
class EvidenceCache:
    def __init__(self, default_ttl_seconds: int = 900) -> None:
        self.default_ttl_seconds = default_ttl_seconds
        self._items: dict[tuple[str, str], dict[str, Any]] = {}

    def put(self, *, event_id: str, evidence_id: str, summary: dict[str, Any], evidence: dict[str, Any], correlated_flows: list[dict[str, Any]], raw_window: dict[str, Any] | None) -> None:
        self._items[(event_id, evidence_id)] = {
            "expires_at": time.time() + self.default_ttl_seconds,
            "summary": summary,
            "evidence": evidence,
            "correlated_flows": correlated_flows,
            "raw_window": raw_window,
        }

    def get(self, event_id: str, evidence_id: str, *, level: str) -> dict[str, Any]:
        item = self._items[(event_id, evidence_id)]
        payload = {"summary": item["summary"]}
        if level in {"evidence_plus", "correlated_flows", "raw_window"}:
            payload["evidence"] = item["evidence"]
        if level in {"correlated_flows", "raw_window"}:
            payload["correlated_flows"] = item["correlated_flows"]
        if level == "raw_window":
            payload["raw_window"] = item["raw_window"]
        return payload
```

```python
# edge-agent/app/main.py
evidence_cache = EvidenceCache(default_ttl_seconds=int(os.environ.get("EVIDENCE_CACHE_TTL_SECONDS", "900")))


@app.get("/api/v1/events/{event_id}/context")
async def get_event_context(event_id: str, level: str, evidence_id: str) -> dict[str, Any]:
    payload = evidence_cache.get(event_id, evidence_id, level=level)
    return {"event_id": event_id, "evidence_id": evidence_id, "level": level, "payload": payload}


@app.post("/api/v1/actions")
async def execute_action(request: dict[str, Any]) -> dict[str, Any]:
    action_type = request.get("action_type")
    if action_type == "increase_observation":
        return {"status": "accepted", "action_type": action_type, "tracking_ttl_seconds": 900}
    if action_type == "track_entity":
        return {"status": "accepted", "action_type": action_type, "tracked_entity": request.get("entity")}
    raise HTTPException(status_code=400, detail={"error_code": "UNSUPPORTED_ACTION", "message": f"Unsupported action `{action_type}`."})
```

- [ ] **Step 4: Run the edge pipeline tests**

Run: `rtk pytest edge-agent/tests/test_evidence_cache.py edge-agent/tests/test_pipeline_reporting.py -q`

Expected: PASS, with `task.result["meta"]["central_reporting"]` now also carrying `case_id` and `event_id`.

- [ ] **Step 5: Commit the edge retrieval layer**

```bash
git add edge-agent/app/evidence_cache.py edge-agent/app/main.py edge-agent/tests/test_evidence_cache.py edge-agent/tests/test_pipeline_reporting.py
git commit -m "feat: add edge evidence retrieval and actions"
```

## Task 5: Expose Cases, Reviews, And Corrections In Console

**Files:**
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/App.tsx`
- Create: `console/frontend/src/components/CaseReviewPanel.tsx`
- Modify: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Write failing backend and frontend visibility tests**

```python
def test_list_cases_proxy_returns_case_summaries(client, monkeypatch):
    monkeypatch.setattr(
        main.central_agent_client,
        "list_cases",
        lambda: [{"case_id": "case-001", "status": "investigating", "edge_ids": ["edge1"], "final_label": None}],
    )
    response = client.get("/api/cases")
    assert response.status_code == 200
    assert response.json()[0]["case_id"] == "case-001"
```

```tsx
it('renders case review panel after loading cases', async () => {
  server.use(
    http.get('/api/cases', () => HttpResponse.json([{ case_id: 'case-001', status: 'investigating', edge_ids: ['edge1'] }])),
    http.get('/api/cases/case-001', () => HttpResponse.json({ case_id: 'case-001', timeline: [], review: { decision: 'request_more_context' } })),
  )

  render(<App />)
  expect(await screen.findByText('case-001')).toBeInTheDocument()
  expect(await screen.findByText('request_more_context')).toBeInTheDocument()
})
```

- [ ] **Step 2: Run the console tests**

Run: `rtk pytest console/backend/tests/test_control_plane.py -q`

Run: `rtk npm --prefix console/frontend test -- --runInBand`

Expected: FAIL because the new proxy routes, TS types, and `CaseReviewPanel` do not exist yet.

- [ ] **Step 3: Implement the console case adapters and UI panel**

```python
# console/backend/app/central_client.py
def list_cases(self) -> List[Dict[str, Any]]:
    payload = self._get("/api/v1/cases")
    return payload.get("cases", []) if isinstance(payload, dict) else []


def get_case(self, case_id: str) -> Dict[str, Any]:
    return self._get(f"/api/v1/cases/{case_id}")


def trigger_case_review(self, case_id: str) -> Dict[str, Any]:
    return self._post(f"/api/v1/cases/{case_id}/review")


def list_corrections(self) -> List[Dict[str, Any]]:
    payload = self._get("/api/v1/corrections")
    return payload.get("records", []) if isinstance(payload, dict) else []
```

```tsx
// console/frontend/src/api/client.ts
export async function getCases(): Promise<CaseSummary[]> {
  const response = await fetch('/api/cases')
  if (!response.ok) throw new Error('案件列表获取失败')
  return response.json()
}

export async function getCase(caseId: string): Promise<CaseDetail> {
  const response = await fetch(`/api/cases/${caseId}`)
  if (!response.ok) throw new Error('案件详情获取失败')
  return response.json()
}

// console/frontend/src/App.tsx
const [cases, setCases] = useState<CaseSummary[]>([])
const [selectedCase, setSelectedCase] = useState<CaseDetail | null>(null)

useEffect(() => {
  getCases().then(setCases).catch((error) => setNetworkAnalysisError(error.message))
}, [])
```

```tsx
// console/frontend/src/components/CaseReviewPanel.tsx
type CaseReviewPanelProps = {
  selectedCase: {
    case_id: string
    status: string
    final_label?: string | null
    review?: { decision?: string | null } | null
  } | null
  onRefresh: () => void
}

export function CaseReviewPanel({ selectedCase, onRefresh }: CaseReviewPanelProps) {
  if (!selectedCase) {
    return <section><h3>案件复核</h3><p>选择一个案件以查看 central-agent 的复核与调度状态。</p></section>
  }

  return (
    <section>
      <h3>{selectedCase.case_id}</h3>
      <p>状态: {selectedCase.status}</p>
      <p>最终标签: {selectedCase.final_label ?? '待复核'}</p>
      <p>最近决策: {selectedCase.review?.decision ?? '未执行'}</p>
      <button onClick={onRefresh}>刷新复核</button>
    </section>
  )
}
```

- [ ] **Step 4: Run the console tests and build**

Run: `rtk pytest console/backend/tests/test_control_plane.py -q`

Run: `rtk npm --prefix console/frontend test -- --runInBand`

Run: `rtk npm --prefix console/frontend run build`

Expected: PASS for backend tests, frontend tests, and production build.

- [ ] **Step 5: Commit the console visibility work**

```bash
git add console/backend/app/central_client.py console/backend/app/main.py console/backend/tests/test_control_plane.py console/frontend/src/types/api.ts console/frontend/src/api/client.ts console/frontend/src/App.tsx console/frontend/src/components/CaseReviewPanel.tsx console/frontend/src/App.test.tsx
git commit -m "feat: surface central case review in console"
```

## Task 6: Update Architecture, API, Deployment, And Active Plan Docs

**Files:**
- Modify: `docs/design-docs/architecture.md`
- Modify: `docs/references/api_specs.md`
- Modify: `docs/references/deployment.md`
- Modify: `docs/exec-plans/active-plan.md`

- [ ] **Step 1: Write the doc assertions as lightweight governance checks**

```python
def test_api_spec_mentions_event_package_and_case_review():
    text = Path("docs/references/api_specs.md").read_text(encoding="utf-8")
    assert "/api/v1/events" in text
    assert "/api/v1/cases/{case_id}/review" in text
    assert "correction record" in text.lower()


def test_active_plan_mentions_case_loop_and_training_deferred():
    text = Path("docs/exec-plans/active-plan.md").read_text(encoding="utf-8")
    assert "case" in text.lower()
    assert "training" in text.lower()
    assert "deferred" in text.lower()
```

- [ ] **Step 2: Run the governance checks**

Run: `rtk pytest central-agent/tests/test_contract_governance.py -q`

Expected: FAIL because the new API, deployment, and plan language has not been updated yet.

- [ ] **Step 3: Update the docs to match the new collaboration model**

```markdown
## architecture.md
- Replace the old `edge-agent -> central-agent` archive-only arrow with `event package + retrieval handle`.
- Add the central `ingest -> triage -> investigation -> resolution` loop.
- Add the edge `sense -> assess -> cache -> act` loop and the cache boundary.

## api_specs.md
- Document `POST /api/v1/events`
- Document `GET /api/v1/cases`, `GET /api/v1/cases/{case_id}`, `POST /api/v1/cases/{case_id}/review`
- Document `GET /api/v1/events/{event_id}/context`
- Document `POST /api/v1/actions`
- Document correction record fields and the "training deferred, export reserved" rule

## deployment.md
- Add `EVIDENCE_CACHE_TTL_SECONDS`
- Add central-to-edge connectivity requirement
- Add SQLite backup note for `cases` and `corrections` tables

## active-plan.md
- Add a new work package for case collaboration, edge retrieval, and console visibility
- Mark training execution as deferred but keep export/readiness work in scope
```

- [ ] **Step 4: Re-run the governance checks**

Run: `rtk pytest central-agent/tests/test_contract_governance.py -q`

Expected: PASS, with the repo docs aligned to the implemented contract.

- [ ] **Step 5: Commit the documentation updates**

```bash
git add docs/design-docs/architecture.md docs/references/api_specs.md docs/references/deployment.md docs/exec-plans/active-plan.md central-agent/tests/test_contract_governance.py
git commit -m "docs: align architecture and api specs with case collaboration"
```

## End-To-End Verification

- [ ] Run: `rtk pytest central-agent/tests -q`
  - Expected: PASS
- [ ] Run: `rtk pytest edge-agent/tests -q`
  - Expected: PASS
- [ ] Run: `rtk pytest console/backend/tests -q`
  - Expected: PASS
- [ ] Run: `rtk npm --prefix console/frontend test -- --runInBand`
  - Expected: PASS
- [ ] Run: `rtk npm --prefix console/frontend run build`
  - Expected: PASS
- [ ] Run: `rtk docker compose ps`
  - Expected: `console`, `edge-agent`, `central-agent`, `svm-filter-service`, `llm-service` are healthy or running

## Self-Review

### Spec Coverage

- `event package` contract: Task 1 + Task 3
- `central-agent` case loop and correction logic: Task 2
- `edge-agent` cache/retrieval/action support: Task 4
- cross-edge correlation and review timeline: Task 2 + Task 5
- console/operator visibility: Task 5
- training deferred but readiness preserved: Task 1 + Task 6

### Placeholder Scan

- No `TODO`, `TBD`, or “implement later” placeholders remain in this plan.
- Every task includes concrete files, commands, expected outcomes, and code snippets.

### Type Consistency

- Central uses `event_id`, `case_id`, `CorrectionRecord`, and `EventPackageIn` consistently.
- Edge retrieval APIs use the same `event_id` and `evidence_id` pair exposed by the event package.
- Console adapters consume `/api/v1/cases` and `/api/v1/corrections` using the same field names introduced in central models.
