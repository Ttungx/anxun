from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.storage import ReportStore


class CrossEdgeStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central-agent.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _iso_minutes_ago(self, minutes: int) -> str:
        timestamp = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        return timestamp.isoformat(timespec="microseconds")

    def _event_payload(self, *, event_id: str, edge_id: str, case_id: str | None = None, minutes_ago: int = 5):
        payload = {
            "event_id": event_id,
            "edge_id": edge_id,
            "flow_id": f"flow-{event_id}",
            "session_id": f"session-{event_id}",
            "reported_at": self._iso_minutes_ago(minutes_ago),
            "event": {
                "identity": {"event_id": event_id, "edge_id": edge_id},
                "edge_assessment": {"edge_label": "Suspicious"},
            },
        }
        if case_id is not None:
            payload["case_id"] = case_id
        return payload

    def test_list_recent_events_returns_all_recent_events_with_edge_id(self):
        first = self.store.insert_event(self._event_payload(event_id="event-a", edge_id="edge-a"))
        second = self.store.insert_event(self._event_payload(event_id="event-b", edge_id="edge-b"))

        events = self.store.list_recent_events(hours=24)

        by_id = {event["event_id"]: event for event in events}
        self.assertEqual(by_id["event-a"]["case_id"], first["case_id"])
        self.assertEqual(by_id["event-a"]["edge_id"], "edge-a")
        self.assertEqual(by_id["event-a"]["event"]["identity"]["event_id"], "event-a")
        self.assertEqual(by_id["event-b"]["case_id"], second["case_id"])
        self.assertEqual(by_id["event-b"]["edge_id"], "edge-b")
        self.assertIn("reported_at", by_id["event-a"])
        self.assertIn("received_at", by_id["event-a"])

    def test_list_recent_events_respects_reported_at_time_window(self):
        recent = self.store.insert_event(self._event_payload(event_id="event-recent", edge_id="edge-a", minutes_ago=10))
        self.store.insert_event(self._event_payload(event_id="event-old", edge_id="edge-a", minutes_ago=60 * 48))

        events = self.store.list_recent_events(hours=24)

        self.assertEqual([event["event_id"] for event in events], [recent["event_id"]])

    def test_has_been_reviewed_reflects_case_reviewed_timeline_entry(self):
        created = self.store.insert_event(self._event_payload(event_id="event-a", edge_id="edge-a"))

        self.assertFalse(self.store.has_been_reviewed(created["case_id"]))

        self.store.append_timeline_entry(
            created["case_id"],
            "case_reviewed",
            {"decision": "confirmed"},
        )

        self.assertTrue(self.store.has_been_reviewed(created["case_id"]))

    def test_merge_case_into_moves_events_and_merges_edge_ids(self):
        target = self.store.insert_event(self._event_payload(event_id="event-target", edge_id="edge-a"))
        source = self.store.insert_event(self._event_payload(event_id="event-source", edge_id="edge-b"))

        migrated_count = self.store.merge_case_into(source["case_id"], target["case_id"])

        self.assertEqual(migrated_count, 1)
        target_events = self.store.list_case_events(target["case_id"])
        self.assertEqual([event["event_id"] for event in target_events], ["event-target", "event-source"])
        self.assertEqual(self.store.list_case_events(source["case_id"]), [])
        self.assertEqual(self.store.get_case(target["case_id"])["edge_ids"], ["edge-a", "edge-b"])
        merged_source_case = self.store.get_case(source["case_id"])
        self.assertIsNotNone(merged_source_case)
        self.assertEqual(merged_source_case["status"], "merged")
        self.assertEqual(merged_source_case["final_label"], "merged_into_case")
        self.assertIn(target["case_id"], merged_source_case["resolution_reason"])

    def test_merge_case_into_moves_case_scoped_side_records(self):
        target = self.store.insert_event(self._event_payload(event_id="event-target", edge_id="edge-a"))
        source = self.store.insert_event(self._event_payload(event_id="event-source", edge_id="edge-b"))
        source_case_id = source["case_id"]
        target_case_id = target["case_id"]

        self.store.append_timeline_entry(
            source_case_id,
            "case_reviewed",
            {"decision": "confirmed"},
            created_at=self._iso_minutes_ago(4),
        )
        action_id = self.store.record_action_dispatch(
            case_id=source_case_id,
            edge_id="edge-b",
            event_id="event-source",
            action_type="quarantine_host",
            payload={"host_id": "host-b"},
            dispatched_at=self._iso_minutes_ago(3),
        )
        self.store.insert_correction(
            {
                "record_id": "corr-source",
                "case_id": source_case_id,
                "event_id": "event-source",
                "edge_id": "edge-b",
                "flow_id": "flow-event-source",
                "edge_label": "Suspicious",
                "edge_confidence": 0.7,
                "central_label": "C2",
                "central_confidence": 0.9,
                "correction_reason": "Merged case evidence changed the adjudication.",
                "initial_evidence_summary": {"edge_label": "Suspicious"},
                "retrieved_context_summary": {"peer_edges": ["edge-a"]},
                "model_versions": {"central": "central-v2"},
                "review_status": "confirmed",
                "created_at": self._iso_minutes_ago(2),
            }
        )

        migrated_count = self.store.merge_case_into(source_case_id, target_case_id)

        self.assertEqual(migrated_count, 1)
        target_timeline_types = [
            entry["entry_type"] for entry in self.store.list_case_timeline(target_case_id)
        ]
        self.assertIn("case_reviewed", target_timeline_types)
        self.assertNotIn(
            "case_reviewed",
            [entry["entry_type"] for entry in self.store.list_case_timeline(source_case_id)],
        )
        self.assertEqual(
            [action["action_id"] for action in self.store.list_case_actions(target_case_id)],
            [action_id],
        )
        self.assertEqual(self.store.list_case_actions(source_case_id), [])
        correction_by_id = {
            correction["record_id"]: correction
            for correction in self.store.list_corrections(limit=10)
        }
        self.assertEqual(correction_by_id["corr-source"]["case_id"], target_case_id)
        self.assertIsNotNone(self.store.get_case(source_case_id))


if __name__ == "__main__":
    unittest.main()
