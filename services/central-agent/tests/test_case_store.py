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


def _threat_event_payload(**overrides):
    payload = {
        "event_id": "ev-1",
        "edge_id": "edge1",
        "flow_id": "f1",
        "session_id": "s1",
        "reported_at": "2026-06-18T00:00:00Z",
        "event": {
            "identity": {"flow_id": "f1"},
            "edge_assessment": {"edge_label": "Tinba"},
            "lightweight_evidence": {"iocs": ["8.8.8.8"], "key_tokens": ["dns"]},
            "flow_summary": {"src_ip": "10.0.0.1", "dst_ip": "8.8.8.8"},
        },
    }
    payload.update(overrides)
    return payload


class TestStorageThreatHistorySearch(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central-agent.db"))
        self.store.initialize()
        self.created = self.store.insert_event(_threat_event_payload())
        self.case_id = self.created["case_id"]

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_search_ioc_finds_match(self):
        results = self.store.search_threat_history(query_type="ioc", value="8.8.8.8")
        self.assertTrue(any(r["event_id"] == "ev-1" for r in results))

    def test_search_entity_by_ip(self):
        results = self.store.search_threat_history(query_type="entity", value="8.8.8.8")
        self.assertTrue(any(r["event_id"] == "ev-1" for r in results))

    def test_search_label(self):
        results = self.store.search_threat_history(query_type="label", value="Tinba")
        self.assertTrue(any(r["event_id"] == "ev-1" for r in results))

    def test_search_no_match(self):
        results = self.store.search_threat_history(query_type="ioc", value="1.1.1.1")
        self.assertEqual(results, [])

    def test_search_filter_by_edge_id(self):
        # Insert a second event from a different edge so we can filter it out.
        self.store.insert_event(_threat_event_payload(
            event_id="ev-2", edge_id="edge2", session_id="s2",
        ))
        results = self.store.search_threat_history(
            query_type="ioc", value="8.8.8.8", edge_ids=["edge1"],
        )
        self.assertTrue(all(r["edge_id"] == "edge1" for r in results))
        self.assertTrue(any(r["event_id"] == "ev-1" for r in results))
        self.assertFalse(any(r["event_id"] == "ev-2" for r in results))

    def test_search_returns_match_metadata(self):
        results = self.store.search_threat_history(query_type="ioc", value="8.8.8.8")
        match = results[0]
        for key in ("case_id", "edge_id", "event_id", "matched_signal", "reported_at"):
            self.assertIn(key, match)
        self.assertEqual(match["matched_signal"], "ioc")
        self.assertEqual(match["edge_id"], "edge1")

    def test_search_entity_by_src_ip(self):
        results = self.store.search_threat_history(query_type="entity", value="10.0.0.1")
        self.assertTrue(any(r["event_id"] == "ev-1" for r in results))


class TestStorageEdgePosture(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central-agent.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _recent_iso(self, minutes_ago: int) -> str:
        from datetime import datetime, timedelta, timezone
        ts = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        return ts.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _ingest(self, event_id, edge_id, label, *, session_id, minutes_ago):
        return self.store.insert_event(_threat_event_payload(
            event_id=event_id,
            edge_id=edge_id,
            session_id=session_id,
            reported_at=self._recent_iso(minutes_ago),
            event={
                "identity": {"flow_id": "f1"},
                "edge_assessment": {"edge_label": label},
                "lightweight_evidence": {"iocs": []},
                "flow_summary": {},
            },
        ))

    def test_posture_counts_reports_and_labels(self):
        self._ingest("p1", "edge1", "Tinba", session_id="s1", minutes_ago=30)
        self._ingest("p2", "edge1", "Tinba", session_id="s2", minutes_ago=20)
        self._ingest("p3", "edge1", "Normal", session_id="s3", minutes_ago=10)

        posture = self.store.get_edge_posture("edge1", window_hours=24)
        self.assertEqual(posture["edge_id"], "edge1")
        self.assertEqual(posture["report_count"], 3)
        self.assertEqual(posture["label_distribution"]["Tinba"], 2)
        self.assertEqual(posture["label_distribution"]["Normal"], 1)
        # 2 of 3 are anomalies (Tinba), Normal is not.
        self.assertAlmostEqual(posture["anomaly_rate"], 2 / 3)
        # latest_reported_at corresponds to the most recent ingest (p3, 10m ago).
        self.assertIsNotNone(posture["latest_reported_at"])

    def test_posture_filters_by_edge(self):
        self._ingest("p1", "edge1", "Tinba", session_id="s1", minutes_ago=30)
        self._ingest("p2", "edge2", "Tinba", session_id="s2", minutes_ago=20)

        posture = self.store.get_edge_posture("edge1", window_hours=24)
        self.assertEqual(posture["report_count"], 1)

    def test_posture_filters_old_reports_out_of_window(self):
        self._ingest("p-old", "edge1", "Tinba", session_id="s1", minutes_ago=60 * 48)
        self._ingest("p-new", "edge1", "Tinba", session_id="s2", minutes_ago=5)

        posture = self.store.get_edge_posture("edge1", window_hours=24)
        self.assertEqual(posture["report_count"], 1)

    def test_posture_empty_edge_returns_zeros(self):
        posture = self.store.get_edge_posture("edge-absent", window_hours=24)
        self.assertEqual(posture["report_count"], 0)
        self.assertEqual(posture["label_distribution"], {})
        self.assertEqual(posture["anomaly_rate"], 0.0)
        self.assertIsNone(posture["latest_reported_at"])
