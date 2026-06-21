from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def build_event_payload() -> dict:
    return {
        "edge_id": "edge1",
        "event_id": "event-observe-001",
        "flow_id": "flow-observe-001",
        "session_id": "session-observe-001",
        "source": "edge-agent",
        "reported_at": "2026-05-01T08:00:00Z",
        "event": {
            "identity": {
                "event_id": "event-observe-001",
                "edge_id": "edge1",
                "flow_id": "flow-observe-001",
                "session_id": "session-observe-001",
            },
            "edge_assessment": {
                "edge_label": "Botnet",
                "edge_confidence": 0.88,
            },
            "lightweight_evidence": {"key_tokens": ["dns", "beacon"]},
            "retrieval_handle": {
                "evidence_id": "evidence-observe-001",
                "available_levels": ["summary_plus"],
            },
        },
    }


class ObservabilityApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "central-agent.db"
        os.environ["CENTRAL_AGENT_DB_PATH"] = str(self.db_path)
        sys.modules.pop("app.main", None)
        self.main = importlib.import_module("app.main")
        self.main.store = self.main.ReportStore(str(self.db_path))
        await self.main.startup_event()

    async def asyncTearDown(self) -> None:
        sys.modules.pop("app.main", None)
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        self.tmpdir.cleanup()

    async def _seed_case_with_review_and_action(self) -> str:
        created = await self.main.create_event(self.main.EventPackageIn(**build_event_payload()))
        self.main.store.append_timeline_entry(
            created.case_id,
            "case_reviewed",
            {
                "decision": "confirm",
                "final_label": "Botnet",
                "final_confidence": 0.91,
            },
            created_at="2026-05-01T08:00:03Z",
            agent_role="review",
            runtime="runner",
        )
        self.main.store.resolve_case(
            created.case_id,
            final_label="Botnet",
            final_confidence=0.91,
            resolution_reason="Edge evidence confirmed.",
        )
        self.main.store.record_action_dispatch(
            case_id=created.case_id,
            edge_id="edge1",
            event_id="event-observe-001",
            action_type="track_entity",
            payload={"entity": {"host_id": "asset-17"}},
            runtime="runner",
        )
        return created.case_id

    async def test_observability_summary_reports_case_timeline_action_and_latency_counts(self) -> None:
        await self._seed_case_with_review_and_action()

        with TestClient(self.main.app) as client:
            response = client.get("/api/v1/observability/summary")

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["case_count_by_status"]["resolved"], 1)
        self.assertEqual(body["timeline_event_count_by_agent_role"]["edge"], 1)
        self.assertEqual(body["timeline_event_count_by_agent_role"]["review"], 1)
        self.assertEqual(body["timeline_event_count_by_type"]["case_reviewed"], 1)
        self.assertEqual(body["action_count_by_status"]["sent"], 1)
        self.assertEqual(body["review_decision_latency_ms_avg"], 3000)
        self.assertEqual(body["action_failure_rate"], 0.0)

    async def test_metrics_endpoint_exposes_prometheus_text_for_p6_dashboards(self) -> None:
        await self._seed_case_with_review_and_action()

        with TestClient(self.main.app) as client:
            response = client.get("/metrics")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/plain", response.headers["content-type"])
        text = response.text
        self.assertIn('central_agent_case_total{status="resolved"} 1', text)
        self.assertIn(
            'central_agent_timeline_event_total{agent_role="review",entry_type="case_reviewed"} 1',
            text,
        )
        self.assertIn('central_agent_action_total{status="sent"} 1', text)
        self.assertIn("central_agent_review_decision_latency_ms_avg 3000", text)

    async def test_observability_latency_ignores_human_review_queue_entries(self) -> None:
        created = await self.main.create_event(self.main.EventPackageIn(**build_event_payload()))
        await self.main.request_case_human_review(
            created.case_id,
            self.main.HumanReviewRequestIn(
                reason="Needs analyst confirmation",
                requested_by="review-bot",
            ),
        )
        self.main.store.append_timeline_entry(
            created.case_id,
            "case_reviewed",
            {
                "decision": "confirm",
                "final_label": "Botnet",
                "final_confidence": 0.91,
            },
            created_at="2026-05-01T08:00:07Z",
            agent_role="review",
            runtime="runner",
        )

        with TestClient(self.main.app) as client:
            response = client.get("/api/v1/observability/summary")

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["timeline_event_count_by_type"]["case_reviewed"], 2)
        self.assertEqual(body["review_decision_latency_ms_avg"], 7000)
