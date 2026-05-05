"""Tests for the P1 case_actions state machine APIs."""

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


def build_event_payload(
    edge_id: str,
    event_id: str,
    *,
    thin_evidence: bool = False,
) -> dict:
    payload = {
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
    if thin_evidence:
        payload["event"]["lightweight_evidence"] = {"key_tokens": ["dns"]}
        payload["event"]["retrieval_handle"]["supports_followup_tracking"] = True
    return payload


class CaseActionsApiTests(unittest.IsolatedAsyncioTestCase):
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

    async def _trigger_action_dispatch(self) -> str:
        """Create a thin-evidence case, review it, and return case_id.

        The review will dispatch an ``increase_observation`` action without
        calling the LLM.
        """
        self.main.edge_client.request_context = AsyncMock(
            return_value={
                "event_id": "event-action-001",
                "evidence_id": "evidence-event-action-001",
                "level": "summary_plus",
                "payload": {"summary": {"packet_count": 8}},
            }
        )
        self.main.edge_client.dispatch_action = AsyncMock(
            return_value={
                "status": "accepted",
                "action_type": "increase_observation",
                "case_id": "case-dummy",
                "event_id": "event-action-001",
                "tracking_ttl_seconds": 900,
            }
        )
        self.main.llm_client.analyze = AsyncMock()

        created = await self.main.create_event(
            self.main.EventPackageIn(
                **build_event_payload("edge1", "event-action-001", thin_evidence=True)
            )
        )
        await self.main.review_case(created.case_id)
        return created.case_id

    async def test_dispatching_action_records_into_case_actions(self) -> None:
        case_id = await self._trigger_action_dispatch()
        detail = await self.main.get_case(case_id)
        self.assertEqual(len(detail.actions), 1, f"expected one recorded action, got {detail.actions}")
        action = detail.actions[0]
        self.assertEqual(action.case_id, case_id)
        self.assertEqual(action.action_type, "increase_observation")
        self.assertEqual(action.status, "sent")
        self.assertEqual(action.edge_id, "edge1")
        self.assertEqual(action.runtime, "legacy")
        self.assertEqual(action.event_id, "event-action-001")
        self.assertIsNotNone(action.response)

    async def test_list_case_actions_endpoint_returns_dispatched_actions(self) -> None:
        case_id = await self._trigger_action_dispatch()
        with TestClient(self.main.app) as client:
            response = client.get(f"/api/v1/cases/{case_id}/actions")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["case_id"], case_id)
        self.assertEqual(len(body["actions"]), 1)
        self.assertEqual(body["actions"][0]["action_type"], "increase_observation")

    async def test_list_case_actions_endpoint_returns_404_for_missing_case(self) -> None:
        with TestClient(self.main.app) as client:
            response = client.get("/api/v1/cases/missing-case/actions")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error_code"], "CASE_NOT_FOUND")

    async def test_ack_endpoint_moves_action_to_ack_state(self) -> None:
        case_id = await self._trigger_action_dispatch()
        detail = await self.main.get_case(case_id)
        action_id = detail.actions[0].action_id

        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/{case_id}/actions/{action_id}/ack",
                json={"applied": False, "ack_payload": {"reason": "received"}},
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["action"]["status"], "ack")
        self.assertIsNotNone(body["action"]["ack_at"])
        self.assertIsNone(body["action"]["applied_at"])

        refreshed = await self.main.get_case(case_id)
        timeline_types = [entry["entry_type"] for entry in refreshed.timeline]
        self.assertIn("action_acknowledged", timeline_types)
        ack_entry = next(e for e in refreshed.timeline if e["entry_type"] == "action_acknowledged")
        self.assertEqual(ack_entry["agent_role"], "edge")
        self.assertEqual(ack_entry["payload"]["action_id"], action_id)

    async def test_ack_endpoint_moves_action_to_applied_when_applied_true(self) -> None:
        case_id = await self._trigger_action_dispatch()
        detail = await self.main.get_case(case_id)
        action_id = detail.actions[0].action_id

        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/{case_id}/actions/{action_id}/ack",
                json={"applied": True, "ack_payload": {"observation_window": 120}},
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["action"]["status"], "applied")
        self.assertIsNotNone(body["action"]["applied_at"])

        refreshed = await self.main.get_case(case_id)
        timeline_types = [entry["entry_type"] for entry in refreshed.timeline]
        self.assertIn("observation_adjusted", timeline_types)

    async def test_ack_endpoint_rejects_unknown_action(self) -> None:
        case_id = await self._trigger_action_dispatch()
        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/{case_id}/actions/unknown-action/ack",
                json={"applied": False, "ack_payload": {}},
            )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error_code"], "CASE_ACTION_NOT_FOUND")

    async def test_ack_endpoint_rejects_action_attached_to_other_case(self) -> None:
        case_id = await self._trigger_action_dispatch()
        detail = await self.main.get_case(case_id)
        action_id = detail.actions[0].action_id
        with TestClient(self.main.app) as client:
            response = client.post(
                f"/api/v1/cases/other-case/actions/{action_id}/ack",
                json={"applied": False, "ack_payload": {}},
            )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error_code"], "CASE_ACTION_NOT_FOUND")
