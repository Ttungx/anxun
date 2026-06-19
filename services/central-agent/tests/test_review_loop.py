import unittest
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock

from fastapi import HTTPException

from app.edge_client import EdgeClient
from app.review_loop import ReviewLoop
from app.storage import ReportStore


class FakeStore:
    def __init__(
        self,
        event_edge_label: str,
        available_levels: list[str],
        *,
        edge_confidence: float = 0.76,
        lightweight_evidence: dict | None = None,
    ):
        if lightweight_evidence is None:
            lightweight_evidence = {"key_tokens": ["dns"]}
        self.corrections: list[dict] = []
        self.timeline: list[dict] = []
        self.resolve_calls: list[dict] = []
        self._case = {
            "case_id": "case-001",
            "status": "investigating",
            "priority": "medium",
            "edge_ids": ["edge-a"],
        }
        self._events = [
            {
                "event_id": "event-001",
                "edge_id": "edge-a",
                "flow_id": "flow-001",
                "event": {
                    "identity": {"flow_id": "flow-001"},
                    "edge_assessment": {
                        "edge_label": event_edge_label,
                        "edge_confidence": edge_confidence,
                    },
                    "lightweight_evidence": lightweight_evidence,
                    "retrieval_handle": {
                        "evidence_id": "evidence-001",
                        "available_levels": available_levels,
                    },
                },
            }
        ]

    def get_case(self, case_id: str) -> dict:
        return dict(self._case) if case_id == self._case["case_id"] else None

    def list_case_events(self, case_id: str) -> list[dict]:
        if case_id != self._case["case_id"]:
            return []
        return [dict(item) for item in self._events]

    def build_correlation_summary(self, case_id: str) -> dict:
        return {"case_id": case_id, "peer_edges": ["edge-b"], "event_count": len(self._events)}

    def append_timeline_entry(self, case_id: str, entry_type: str, payload: dict) -> None:
        self.timeline.append({"entry_type": entry_type, "payload": payload})

    def list_case_timeline(self, case_id: str, limit: int = 100) -> list[dict]:
        return list(self.timeline[-limit:])

    def has_pending_context_request(
        self,
        case_id: str,
        *,
        event_id: str,
        evidence_id: str,
    ) -> bool:
        latest_matching_index: int | None = None
        for index, entry in enumerate(self.timeline):
            if entry.get("entry_type") != "context_requested":
                continue
            payload = entry.get("payload", {})
            if payload.get("event_id") == event_id and payload.get("evidence_id") == evidence_id:
                latest_matching_index = index
        if latest_matching_index is None:
            return False
        for entry in self.timeline[latest_matching_index + 1 :]:
            if entry.get("entry_type") in {"event_ingested", "context_received", "context_attached"}:
                return False
        return True

    def resolve_case(
        self,
        case_id: str,
        *,
        final_label: str,
        final_confidence: float,
        resolution_reason: str,
    ) -> None:
        self.resolve_calls.append(
            {
                "case_id": case_id,
                "final_label": final_label,
                "final_confidence": final_confidence,
                "resolution_reason": resolution_reason,
            }
        )
        self._case.update(
            {
                "status": "resolved",
                "final_label": final_label,
                "final_confidence": final_confidence,
                "resolution_reason": resolution_reason,
            }
        )

    def insert_correction(self, record: dict) -> None:
        self.corrections.append(record)


class ReviewLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_requests_more_context_and_dispatches_increase_observation(self):
        store = FakeStore(
            event_edge_label="Botnet",
            edge_confidence=0.94,
            lightweight_evidence={"key_tokens": ["dns"]},
            available_levels=["summary_plus", "correlated_flows"],
        )
        edge_client = AsyncMock()
        edge_client.request_context.return_value = {
            "event_id": "event-001",
            "evidence_id": "evidence-001",
            "level": "summary_plus",
            "payload": {"summary": {"packet_count": 8}},
        }
        edge_client.dispatch_action.return_value = {
            "status": "accepted",
            "action_type": "increase_observation",
            "case_id": "case-001",
            "event_id": "event-001",
            "tracking_ttl_seconds": 900,
        }
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock()
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "request_more_context")
        edge_client.request_context.assert_awaited_once()
        edge_client.dispatch_action.assert_awaited_once_with(
            edge_id="edge-a",
            action_type="increase_observation",
            case_id="case-001",
            event_id="event-001",
            payload={},
        )
        llm_client.analyze.assert_not_awaited()
        self.assertEqual(store.timeline[-1]["entry_type"], "edge_action_dispatched")
        self.assertEqual(store.timeline[-1]["payload"]["action_type"], "increase_observation")
        self.assertIn("edge_id", store.timeline[-1]["payload"])
        self.assertIn("event_id", store.timeline[-1]["payload"])
        self.assertIn("response", store.timeline[-1]["payload"])
        self.assertEqual(store.resolve_calls, [])

    async def test_review_requests_more_context_when_evidence_is_thin(self):
        store = FakeStore(
            event_edge_label="Botnet",
            edge_confidence=0.94,
            lightweight_evidence={"key_tokens": ["dns"]},
            available_levels=["summary_plus", "correlated_flows"],
        )
        edge_client = AsyncMock()
        edge_client.request_context.return_value = {
            "status": "requested",
            "level": "summary_plus",
            "event_id": "event-001",
        }
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock()
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "request_more_context")
        edge_client.request_context.assert_awaited_once()
        edge_client.dispatch_action.assert_awaited_once_with(
            edge_id="edge-a",
            action_type="increase_observation",
            case_id="case-001",
            event_id="event-001",
            payload={},
        )
        llm_client.analyze.assert_not_awaited()
        self.assertEqual(store.timeline[-2]["entry_type"], "context_requested")
        self.assertEqual(store.timeline[-1]["entry_type"], "edge_action_dispatched")
        self.assertEqual(store.resolve_calls, [])

    async def test_review_writes_correction_when_central_changes_label(self):
        store = FakeStore(
            event_edge_label="Botnet",
            available_levels=["summary_plus"],
            lightweight_evidence={
                "key_tokens": ["dns", "txt"],
                "protocol_anomalies": ["beaconing"],
            },
        )
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "C2",
                    "confidence": 0.91,
                    "reason": "Repeated beaconing across two edges.",
                },
            }
        )
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=AsyncMock())

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "correct")
        self.assertEqual(result["final_label"], "C2")
        self.assertEqual(store.timeline[-1]["entry_type"], "case_reviewed")
        self.assertEqual(store.timeline[-1]["payload"]["decision"], "correct")
        self.assertEqual(store.timeline[-1]["payload"]["final_label"], "C2")
        self.assertEqual(store.timeline[-1]["payload"]["resolution_reason"], result["reason"])
        self.assertEqual(store.resolve_calls[-1]["final_label"], "C2")
        self.assertEqual(store.corrections[-1]["central_label"], "C2")

    async def test_review_dispatches_track_entity_after_high_confidence_resolution(self):
        store = FakeStore(
            event_edge_label="Botnet",
            available_levels=["summary_plus"],
            lightweight_evidence={
                "key_tokens": ["dns", "txt"],
                "protocol_anomalies": ["beaconing"],
            },
        )
        store._events[0]["event"]["flow_summary"] = {"dst_ip": "203.0.113.8"}
        store._events[0]["event"]["retrieval_handle"]["supports_followup_tracking"] = True
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "C2",
                    "confidence": 0.93,
                    "reason": "Cross-edge behavior matches C2 beaconing.",
                },
            }
        )
        edge_client = AsyncMock()
        edge_client.dispatch_action.return_value = {
            "status": "accepted",
            "action_type": "track_entity",
            "case_id": "case-001",
            "event_id": "event-001",
            "tracked_entity": "203.0.113.8",
        }
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "correct")
        edge_client.dispatch_action.assert_awaited_once_with(
            edge_id="edge-a",
            action_type="track_entity",
            case_id="case-001",
            event_id="event-001",
            payload={"entity": "203.0.113.8"},
        )
        self.assertEqual(store.timeline[-1]["entry_type"], "edge_action_dispatched")
        self.assertEqual(store.timeline[-1]["payload"]["action_type"], "track_entity")

    async def test_review_does_not_repeat_context_request_without_new_events(self):
        store = FakeStore(
            event_edge_label="Botnet",
            edge_confidence=0.88,
            lightweight_evidence={"key_tokens": ["dns"]},
            available_levels=["summary_plus"],
        )
        edge_client = AsyncMock()
        edge_client.request_context.return_value = {
            "status": "requested",
            "level": "summary_plus",
            "event_id": "event-001",
        }
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.9,
                    "reason": "No additional context arrived; keep current label.",
                },
            }
        )
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)

        first = await loop.review_case("case-001")
        second = await loop.review_case("case-001")

        self.assertEqual(first["decision"], "request_more_context")
        self.assertEqual(second["decision"], "confirm")
        self.assertEqual(edge_client.request_context.await_count, 1)
        llm_client.analyze.assert_awaited_once()


class ReviewLoopStoreIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central-agent.db"))
        self.store.initialize()
        created = self.store.insert_event(
            {
                "event_id": "event-001",
                "edge_id": "edge-a",
                "flow_id": "flow-001",
                "session_id": "session-001",
                "reported_at": "2026-04-12T10:00:00Z",
                "received_at": "2026-04-12T10:00:00Z",
                "event": {
                    "identity": {"flow_id": "flow-001"},
                    "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.9},
                    "lightweight_evidence": {"key_tokens": ["dns"]},
                    "retrieval_handle": {
                        "evidence_id": "evidence-001",
                        "available_levels": ["summary_plus"],
                    },
                },
            }
        )
        self.case_id = created["case_id"]
        for seq in range(260):
            self.store.append_timeline_entry(
                self.case_id,
                "heartbeat",
                {"seq": seq},
            )

    def tearDown(self):
        self.tmpdir.cleanup()

    async def test_long_history_after_context_request_still_blocks_duplicate_request(self):
        edge_client = AsyncMock()
        edge_client.request_context.return_value = {
            "status": "requested",
            "level": "summary_plus",
            "event_id": "event-001",
        }
        edge_client.dispatch_action.return_value = {
            "status": "accepted",
            "action_type": "increase_observation",
            "case_id": self.case_id,
            "event_id": "event-001",
            "tracking_ttl_seconds": 900,
        }
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.93,
                    "reason": "No new context attached yet; keep current label.",
                },
            }
        )
        loop = ReviewLoop(store=self.store, llm_client=llm_client, edge_client=edge_client)

        first = await loop.review_case(self.case_id)
        for seq in range(500, 760):
            self.store.append_timeline_entry(
                self.case_id,
                "heartbeat",
                {"seq": seq},
            )
        second = await loop.review_case(self.case_id)

        self.assertEqual(first["decision"], "request_more_context")
        self.assertEqual(second["decision"], "confirm")
        self.assertEqual(edge_client.request_context.await_count, 1)
        self.assertEqual(edge_client.dispatch_action.await_count, 1)
        llm_client.analyze.assert_awaited_once()


class ReviewLoopCrossEdgeContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_returns_cross_edge_context_for_resolved_case(self):
        store = FakeStore(
            event_edge_label="Botnet",
            available_levels=["summary_plus"],
            lightweight_evidence={"key_tokens": ["dns", "txt"]},
        )
        store._case["edge_ids"] = ["edge-a", "edge-b"]
        store.build_correlation_summary = lambda case_id: {
            "case_id": case_id,
            "edge_ids": ["edge-a", "edge-b"],
            "cross_edge_signal_count": 1,
            "cross_edge_signals": [
                {
                    "signal_type": "shared_ioc",
                    "signal_key": "ioc",
                    "signal_value": "dns:bad.example",
                    "edge_ids": ["edge-a", "edge-b"],
                    "event_ids": ["event-001", "event-002"],
                    "source_paths": ["event.lightweight_evidence.iocs[]"],
                }
            ],
            "time_window": {"window_seconds": 240},
        }
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.93,
                    "reason": "Signals across both edges confirm the label.",
                },
            }
        )
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=AsyncMock())

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "confirm")
        self.assertEqual(result["context"]["review_scope"], "cross_edge")
        self.assertEqual(result["context"]["signal_count"], 1)
        self.assertEqual(result["context"]["correlated_edge_ids"], ["edge-a", "edge-b"])
        self.assertEqual(store.timeline[-1]["entry_type"], "case_reviewed")
        self.assertEqual(store.timeline[-1]["payload"]["decision"], "confirm")
        self.assertEqual(store.timeline[-1]["payload"]["review_scope"], "cross_edge")
        self.assertEqual(store.timeline[-1]["payload"]["resolution_reason"], result["reason"])


class EdgeClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_dispatch_action_posts_supported_payload(self):
        client = EdgeClient(edge_url_map={"edge-a": "http://edge-a:8002"})
        client._post_json = AsyncMock(
            return_value={"status": "accepted", "action_type": "increase_observation"}
        )

        result = await client.dispatch_action(
            edge_id="edge-a",
            action_type="increase_observation",
            case_id="case-001",
            event_id="event-001",
            payload={"tracking_ttl_seconds": 900},
        )

        self.assertEqual(result["status"], "accepted")
        client._post_json.assert_awaited_once_with(
            "http://edge-a:8002/api/v1/actions",
            json_body={
                "action_type": "increase_observation",
                "case_id": "case-001",
                "event_id": "event-001",
                "tracking_ttl_seconds": 900,
            },
            edge_id="edge-a",
        )

    async def test_request_context_rejects_unmapped_edge_id(self):
        client = EdgeClient(edge_url_map={"edge-a": "http://edge-a:8002"})

        with self.assertRaises(HTTPException) as exc:
            await client.request_context(
                edge_id="edge-b",
                event_id="event-001",
                evidence_id="evidence-001",
                level="summary_plus",
            )

        self.assertEqual(exc.exception.status_code, 400)
        self.assertEqual(exc.exception.detail["error_code"], "EDGE_CONTEXT_UNMAPPED_EDGE")

    async def test_request_context_rejects_unsafe_edge_id(self):
        client = EdgeClient(edge_url_map={"edge-a": "http://edge-a:8002"})

        with self.assertRaises(HTTPException) as exc:
            await client.request_context(
                edge_id="edge-a.local",
                event_id="event-001",
                evidence_id="evidence-001",
                level="summary_plus",
            )

        self.assertEqual(exc.exception.status_code, 400)
        self.assertEqual(exc.exception.detail["error_code"], "EDGE_CONTEXT_UNSAFE_EDGE_ID")

    async def test_request_context_handles_non_json_responses_as_structured_failure(self):
        client = EdgeClient(edge_url_map={"edge-a": "http://edge-a:8002"})
        client._fetch_json = AsyncMock(side_effect=ValueError("invalid-json"))

        with self.assertRaises(HTTPException) as exc:
            await client.request_context(
                edge_id="edge-a",
                event_id="event-001",
                evidence_id="evidence-001",
                level="summary_plus",
            )

        self.assertEqual(exc.exception.status_code, 503)
        self.assertEqual(exc.exception.detail["error_code"], "EDGE_CONTEXT_INVALID_RESPONSE")
