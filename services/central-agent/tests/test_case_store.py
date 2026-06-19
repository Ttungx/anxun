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

    def _event_payload(self, **overrides):
        payload = {
            "event_id": "event-001",
            "edge_id": "edge-a",
            "flow_id": "flow-001",
            "session_id": "session-001",
            "reported_at": "2026-04-12T08:00:00Z",
            "event": {
                "identity": {
                    "event_id": "event-001",
                    "edge_id": "edge-a",
                    "flow_id": "flow-001",
                },
                "edge_assessment": {
                    "edge_label": "Botnet",
                    "edge_confidence": 0.76,
                },
                "retrieval_handle": {
                    "evidence_id": "evidence-001",
                    "available_levels": ["summary_plus"],
                },
            },
        }
        payload.update(overrides)
        return payload

    def test_insert_event_creates_case_and_latest_timeline_entry(self):
        event = self._event_payload()

        created = self.store.insert_event(event)
        case = self.store.get_case(created["case_id"])
        timeline = self.store.list_case_timeline(created["case_id"])

        self.assertEqual(case["status"], "new")
        self.assertEqual(case["edge_ids"], ["edge-a"])
        self.assertEqual(timeline[-1]["entry_type"], "event_ingested")

    def test_insert_correction_persists_edge_and_central_decisions(self):
        created = self.store.insert_event(self._event_payload())
        case_id = created["case_id"]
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

    def test_append_timeline_entry_rejects_unknown_case(self):
        with self.assertRaises(ValueError):
            self.store.append_timeline_entry(
                "case-missing",
                "event_ingested",
                {"event_id": "event-001"},
            )

    def test_insert_correction_rejects_missing_case_or_event(self):
        with self.assertRaises(ValueError):
            self.store.insert_correction(
                {
                    "record_id": "corr-missing-case",
                    "case_id": "case-missing",
                    "event_id": "event-001",
                    "edge_id": "edge-a",
                    "flow_id": "flow-001",
                    "edge_label": "Botnet",
                    "central_label": "C2",
                    "correction_reason": "Missing case should be rejected.",
                }
            )

        case_id = self.store.create_case(edge_ids=["edge-a"], primary_event_id="event-001")
        with self.assertRaises(ValueError):
            self.store.insert_correction(
                {
                    "record_id": "corr-missing-event",
                    "case_id": case_id,
                    "event_id": "event-missing",
                    "edge_id": "edge-a",
                    "flow_id": "flow-001",
                    "edge_label": "Botnet",
                    "central_label": "C2",
                    "correction_reason": "Missing event should be rejected.",
                }
            )

    def test_insert_event_rejects_invalid_required_identifiers(self):
        invalid_type = self._event_payload(event_id=1001)
        with self.assertRaises(ValueError):
            self.store.insert_event(invalid_type)

        blank_id = self._event_payload(flow_id="   ")
        with self.assertRaises(ValueError):
            self.store.insert_event(blank_id)

    def test_insert_event_normalizes_timestamps_to_utc_for_stable_sorting(self):
        created = self.store.insert_event(
            self._event_payload(
                reported_at="2026-04-12T16:00:00+08:00",
                received_at="2026-04-12T03:00:00-05:00",
            )
        )

        timeline = self.store.list_case_timeline(created["case_id"])
        self.assertEqual(created["reported_at"], "2026-04-12T08:00:00.000000+00:00")
        self.assertEqual(created["received_at"], "2026-04-12T08:00:00.000000+00:00")
        self.assertEqual(timeline[-1]["created_at"], "2026-04-12T08:00:00.000000+00:00")
