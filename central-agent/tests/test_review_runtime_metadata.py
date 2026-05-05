"""Tests that both review runtimes stamp agent_role + runtime metadata consistently.

Parity between the legacy ``ReviewLoop`` and the LangGraph runtime is what lets
the cockpit display a single timeline that behaves the same regardless of how
the case was reviewed.
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def build_event_payload(edge_id: str, event_id: str) -> dict:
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
            "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.88},
            "lightweight_evidence": {"key_tokens": ["dns", "txt"]},
            "retrieval_handle": {
                "evidence_id": f"evidence-{event_id}",
                "available_levels": ["summary_plus"],
            },
        },
    }


class ReviewRuntimeMetadataTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        self._saved_runtime = os.environ.get("CENTRAL_AGENT_REVIEW_RUNTIME")
        self._saved_checkpoint_db_path = os.environ.get(
            "CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"
        )
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_RUNTIME", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH", None)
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
        os.environ.pop("CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        if self._saved_runtime is not None:
            os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = self._saved_runtime
        if self._saved_checkpoint_db_path is not None:
            os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = self._saved_checkpoint_db_path
        self.tmpdir.cleanup()

    def _set_llm_confirm(self) -> None:
        self.main.llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-metadata",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.9,
                    "reason": "Edge label matches evidence.",
                },
            }
        )

    async def test_legacy_runtime_stamps_runtime_legacy_on_review_entry(self) -> None:
        self._set_llm_confirm()
        created = await self.main.create_event(
            self.main.EventPackageIn(**build_event_payload("edge1", "event-legacy-001"))
        )
        os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "legacy"
        await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)
        review_entry = next(e for e in detail.timeline if e["entry_type"] == "case_reviewed")
        self.assertEqual(review_entry["runtime"], "legacy")
        self.assertEqual(review_entry["agent_role"], "review")
        self.assertEqual(detail.runtime, "legacy")

    async def test_langgraph_runtime_stamps_runtime_langgraph_on_review_entry(self) -> None:
        self._set_llm_confirm()
        created = await self.main.create_event(
            self.main.EventPackageIn(**build_event_payload("edge1", "event-lg-001"))
        )
        os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
        os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = str(
            Path(self.tmpdir.name) / "langgraph-checkpoints.db"
        )
        await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)
        review_entry = next(e for e in detail.timeline if e["entry_type"] == "case_reviewed")
        self.assertEqual(review_entry["runtime"], "langgraph")
        self.assertEqual(review_entry["agent_role"], "review")
        self.assertEqual(detail.runtime, "langgraph")

    async def test_runtime_query_parameter_overrides_env_runtime(self) -> None:
        self._set_llm_confirm()
        created = await self.main.create_event(
            self.main.EventPackageIn(**build_event_payload("edge1", "event-override-001"))
        )
        # env says legacy, but the request asks for langgraph
        os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "legacy"
        os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = str(
            Path(self.tmpdir.name) / "langgraph-checkpoints-override.db"
        )
        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/{created.case_id}/review?runtime=langgraph"
            )
        self.assertEqual(response.status_code, 200, response.text)
        detail = await self.main.get_case(created.case_id)
        review_entry = next(e for e in detail.timeline if e["entry_type"] == "case_reviewed")
        self.assertEqual(review_entry["runtime"], "langgraph")

    async def test_runtime_query_parameter_rejects_unknown_runtime(self) -> None:
        self._set_llm_confirm()
        created = await self.main.create_event(
            self.main.EventPackageIn(**build_event_payload("edge1", "event-bad-runtime"))
        )
        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/{created.case_id}/review?runtime=not-real"
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "REVIEW_RUNTIME_UNSUPPORTED")

    async def test_actions_dispatched_by_legacy_runtime_record_runtime_legacy(self) -> None:
        # Thin evidence case: request_more_context path dispatches increase_observation.
        self.main.edge_client.request_context = AsyncMock(
            return_value={
                "event_id": "event-legacy-action",
                "evidence_id": "evidence-event-legacy-action",
                "level": "summary_plus",
                "payload": {"summary": {"packet_count": 8}},
            }
        )
        self.main.edge_client.dispatch_action = AsyncMock(
            return_value={
                "status": "accepted",
                "action_type": "increase_observation",
                "case_id": "case-dummy",
                "event_id": "event-legacy-action",
                "tracking_ttl_seconds": 900,
            }
        )
        self.main.llm_client.analyze = AsyncMock()

        payload = build_event_payload("edge1", "event-legacy-action")
        payload["event"]["lightweight_evidence"] = {"key_tokens": ["dns"]}
        payload["event"]["retrieval_handle"]["supports_followup_tracking"] = True
        created = await self.main.create_event(self.main.EventPackageIn(**payload))

        os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "legacy"
        await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)
        self.assertEqual(len(detail.actions), 1)
        self.assertEqual(detail.actions[0].runtime, "legacy")

    async def test_actions_dispatched_by_langgraph_runtime_record_runtime_langgraph(self) -> None:
        self.main.edge_client.request_context = AsyncMock(
            return_value={
                "event_id": "event-lg-action",
                "evidence_id": "evidence-event-lg-action",
                "level": "summary_plus",
                "payload": {"summary": {"packet_count": 8}},
            }
        )
        self.main.edge_client.dispatch_action = AsyncMock(
            return_value={
                "status": "accepted",
                "action_type": "increase_observation",
                "case_id": "case-dummy",
                "event_id": "event-lg-action",
                "tracking_ttl_seconds": 900,
            }
        )
        self.main.llm_client.analyze = AsyncMock()

        payload = build_event_payload("edge1", "event-lg-action")
        payload["event"]["lightweight_evidence"] = {"key_tokens": ["dns"]}
        payload["event"]["retrieval_handle"]["supports_followup_tracking"] = True
        created = await self.main.create_event(self.main.EventPackageIn(**payload))

        os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
        os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = str(
            Path(self.tmpdir.name) / "lg-action-checkpoints.db"
        )
        await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)
        self.assertEqual(len(detail.actions), 1)
        self.assertEqual(detail.actions[0].runtime, "langgraph")
