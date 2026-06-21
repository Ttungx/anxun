"""Tests for the P1 collaboration-aware timeline APIs.

Covers:
* ``GET /api/v1/cases/{case_id}/timeline`` with role / since / limit filters.
* ``CaseDetailResponse`` now surfaces ``runtime`` and ``decision_trace``.
* Existing ``timeline`` shape still carries the review payload fields so that
  the cockpit and the review contract keep working together.
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def build_event_payload(edge_id: str, event_id: str, *, edge_label: str = "Botnet") -> dict:
    return {
        "edge_id": edge_id,
        "event_id": event_id,
        "flow_id": f"flow-{event_id}",
        "session_id": f"session-{event_id}",
        "source": "edge-agent",
        "event": {
            "identity": {
                "event_id": event_id,
                "edge_id": edge_id,
                "flow_id": f"flow-{event_id}",
                "session_id": f"session-{event_id}",
            },
            "edge_assessment": {
                "edge_label": edge_label,
                "edge_confidence": 0.88,
            },
            "lightweight_evidence": {"key_tokens": ["dns", "txt"]},
            "retrieval_handle": {
                "evidence_id": f"evidence-{event_id}",
                "available_levels": ["summary_plus"],
            },
        },
    }


def _adjudication_result(final_label: str, confidence: float, reason: str, *, model: str = "mock-case-model"):
    from app.agent.result import AgentResult

    return AgentResult(
        intent="adjudicate",
        decision=None,
        final_label=None,
        confidence=None,
        reason=reason,
        reasoning_trace=[
            {
                "step": 1,
                "tool": "resolve_case",
                "arguments": {
                    "case_id": "ignored",
                    "final_label": final_label,
                    "confidence": confidence,
                    "reason": reason,
                },
                "finding": {"case_id": "ignored", "status": "resolved", "final_label": final_label},
            }
        ],
        analysis={},
        context_budget_used=0,
        iterations=1,
        degraded=False,
        model=model,
        provider_response_id="resp-timeline",
    )


class CaseTimelineApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_RUNTIME", None)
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
        os.environ.pop("CENTRAL_AGENT_REVIEW_RUNTIME", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        self.tmpdir.cleanup()

    async def _create_and_review_case(self, event_id: str = "event-timeline-001") -> str:
        runner_mock = MagicMock()
        runner_mock.run = AsyncMock(
            return_value=_adjudication_result(
                "Botnet",
                0.91,
                "Edge label matches evidence.",
            )
        )
        created = await self.main.create_event(
            self.main.EventPackageIn(**build_event_payload("edge1", event_id))
        )
        with patch("app.main.get_runner", return_value=runner_mock):
            await self.main.review_case(created.case_id)
        return created.case_id

    async def test_timeline_entries_carry_agent_role_and_runtime(self) -> None:
        case_id = await self._create_and_review_case()
        detail = await self.main.get_case(case_id)
        self.assertTrue(detail.timeline, "case detail must include timeline entries")

        by_type = {entry["entry_type"]: entry for entry in detail.timeline}
        self.assertEqual(by_type["event_ingested"]["agent_role"], "edge")
        self.assertEqual(by_type["case_reviewed"]["agent_role"], "review")
        self.assertEqual(by_type["case_reviewed"]["runtime"], "runner")
        # event_ingested happens before the review pipeline runs, so runtime is None.
        self.assertIsNone(by_type["event_ingested"]["runtime"])

    async def test_case_detail_exposes_runtime_and_decision_trace(self) -> None:
        case_id = await self._create_and_review_case()
        detail = await self.main.get_case(case_id)
        self.assertEqual(detail.runtime, "runner")
        self.assertTrue(detail.decision_trace, "decision_trace must not be empty")
        trace_types = [entry["entry_type"] for entry in detail.decision_trace]
        self.assertIn("event_ingested", trace_types)
        self.assertIn("case_reviewed", trace_types)
        review_trace = next(e for e in detail.decision_trace if e["entry_type"] == "case_reviewed")
        self.assertEqual(review_trace["agent_role"], "review")
        self.assertEqual(review_trace["runtime"], "runner")

    async def test_get_case_timeline_endpoint_returns_all_entries_by_default(self) -> None:
        case_id = await self._create_and_review_case()
        with TestClient(self.main.app) as client:
            response = client.get(f"/api/v1/cases/{case_id}/timeline")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["case_id"], case_id)
        self.assertTrue(body["entries"], "timeline must include entries")
        kinds = {entry["entry_type"] for entry in body["entries"]}
        self.assertIn("event_ingested", kinds)
        self.assertIn("case_reviewed", kinds)

    async def test_get_case_timeline_endpoint_filters_by_role(self) -> None:
        case_id = await self._create_and_review_case()
        with TestClient(self.main.app) as client:
            response = client.get(
                f"/api/v1/cases/{case_id}/timeline",
                params={"role": "review"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["entries"])
        self.assertEqual({e["agent_role"] for e in body["entries"]}, {"review"})
        kinds = {entry["entry_type"] for entry in body["entries"]}
        self.assertLessEqual(
            kinds,
            {"case_reviewed", "context_requested", "context_received", "context_attached"},
        )

    async def test_get_case_timeline_endpoint_returns_404_for_missing_case(self) -> None:
        with TestClient(self.main.app) as client:
            response = client.get("/api/v1/cases/missing-case/timeline")
        self.assertEqual(response.status_code, 404)
        payload = response.json()
        self.assertEqual(payload["error_code"], "CASE_NOT_FOUND")

    async def test_get_case_timeline_endpoint_rejects_invalid_since(self) -> None:
        case_id = await self._create_and_review_case()
        with TestClient(self.main.app) as client:
            response = client.get(
                f"/api/v1/cases/{case_id}/timeline",
                params={"since": "not-a-timestamp"},
            )
        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertEqual(payload["error_code"], "CASE_TIMELINE_FILTER_INVALID")

    async def test_get_case_timeline_since_filter_returns_only_newer_entries(self) -> None:
        case_id = await self._create_and_review_case()
        with TestClient(self.main.app) as client:
            response = client.get(f"/api/v1/cases/{case_id}/timeline")
            self.assertEqual(response.status_code, 200)
            entries = response.json()["entries"]
            self.assertTrue(entries)
            # Use the latest entry's timestamp as the cutoff: expect ONLY strictly newer
            # entries (none in this setup) to be returned.
            latest_ts = entries[-1]["created_at"]
            trimmed_response = client.get(
                f"/api/v1/cases/{case_id}/timeline",
                params={"since": latest_ts},
            )
        self.assertEqual(trimmed_response.status_code, 200, trimmed_response.text)
        self.assertEqual(len(trimmed_response.json()["entries"]), 0)
