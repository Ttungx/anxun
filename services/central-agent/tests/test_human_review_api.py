import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path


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
                "edge_confidence": 0.81,
            },
            "lightweight_evidence": {
                "key_tokens": ["dns", "beacon"],
                "summary": "Periodic DNS callbacks observed",
            },
            "retrieval_handle": {
                "evidence_id": f"evidence-{event_id}",
                "available_levels": ["evidence_plus"],
            },
        },
    }


class HumanReviewApiTests(unittest.TestCase):
    def setUp(self):
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "central-agent.db"
        os.environ["CENTRAL_AGENT_DB_PATH"] = str(self.db_path)
        sys.modules.pop("app.main", None)
        self.main = importlib.import_module("app.main")
        self.main.store = self.main.ReportStore(str(self.db_path))

        import asyncio

        asyncio.run(self.main.startup_event())

    def tearDown(self):
        sys.modules.pop("app.main", None)
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        self.tmpdir.cleanup()

    def test_request_human_review_marks_case_and_lists_queue(self):
        async def run_test():
            created = await self.main.create_event(
                self.main.EventPackageIn(**build_event_payload("edge-a", "event-001"))
            )

            queued = await self.main.request_case_human_review(
                created.case_id,
                self.main.HumanReviewRequestIn(
                    reason="Cross-edge evidence still ambiguous",
                    requested_by="analyst-a",
                ),
            )
            filtered = await self.main.list_cases(status="needs_human_review")

            self.assertEqual(queued.case.status, "needs_human_review")
            self.assertEqual(len(filtered.cases), 1)
            self.assertEqual(filtered.cases[0].case_id, created.case_id)

            detail = await self.main.get_case(created.case_id)
            self.assertEqual(detail.status, "needs_human_review")
            self.assertIn("Cross-edge evidence still ambiguous", detail.resolution_reason or "")
            self.assertEqual(detail.timeline[-1]["entry_type"], "case_reviewed")
            self.assertEqual(detail.timeline[-1]["payload"]["decision"], "needs_human_review")

        import asyncio

        asyncio.run(run_test())

    def test_submit_human_review_records_correction_and_resolves_case(self):
        async def run_test():
            created = await self.main.create_event(
                self.main.EventPackageIn(**build_event_payload("edge-b", "event-002"))
            )

            self.main.store.append_timeline_entry(
                created.case_id,
                "context_attached",
                {
                    "event_id": "event-002",
                    "level": "evidence_plus",
                    "context": {
                        "summary": "Manual retrieval shows benign software update traffic",
                        "peer_edges": [],
                    },
                },
                agent_role="edge",
            )

            await self.main.request_case_human_review(
                created.case_id,
                self.main.HumanReviewRequestIn(
                    reason="Needs analyst confirmation",
                    requested_by="review-bot",
                ),
            )

            reviewed = await self.main.submit_case_human_review(
                created.case_id,
                self.main.HumanReviewSubmissionIn(
                    final_label="Benign",
                    reason="Known software update",
                    notes="Matched the approved patch window on the asset.",
                    reviewer="analyst-b",
                ),
            )

            self.assertEqual(reviewed.case.status, "dismissed")
            self.assertEqual(reviewed.case.final_label, "Benign")
            self.assertEqual(reviewed.correction.central_label, "Benign")
            self.assertEqual(reviewed.correction.review_status, "human_reviewed")
            self.assertEqual(reviewed.correction.review_notes, "Matched the approved patch window on the asset.")

            detail = await self.main.get_case(created.case_id)
            self.assertEqual(detail.timeline[-1]["entry_type"], "correction_recorded")
            self.assertEqual(detail.timeline[-1]["payload"]["final_label"], "Benign")
            self.assertEqual(detail.timeline[-1]["payload"]["review_notes"], "Matched the approved patch window on the asset.")

            corrections = await self.main.list_corrections(limit=10)
            self.assertEqual(corrections.records[0].case_id, created.case_id)
            self.assertEqual(corrections.records[0].review_notes, "Matched the approved patch window on the asset.")

        import asyncio

        asyncio.run(run_test())

    def test_submit_human_review_uses_case_primary_event_when_case_has_multiple_events(self):
        async def run_test():
            created = await self.main.create_event(
                self.main.EventPackageIn(
                    **build_event_payload("edge-b", "event-002"),
                    reported_at="2026-05-01T08:00:10Z",
                )
            )
            await self.main.create_event(
                self.main.EventPackageIn(
                    **build_event_payload("edge-c", "event-003", edge_label="Exploit"),
                    reported_at="2026-05-01T08:00:00Z",
                    case_id=created.case_id,
                )
            )

            await self.main.request_case_human_review(
                created.case_id,
                self.main.HumanReviewRequestIn(
                    reason="Needs analyst confirmation",
                    requested_by="review-bot",
                ),
            )

            reviewed = await self.main.submit_case_human_review(
                created.case_id,
                self.main.HumanReviewSubmissionIn(
                    final_label="Benign",
                    reason="Primary event was a known software update",
                    reviewer="analyst-b",
                ),
            )

            self.assertEqual(reviewed.correction.event_id, "event-002")
            self.assertEqual(reviewed.correction.edge_id, "edge-b")
            self.assertEqual(reviewed.correction.flow_id, "flow-event-002")

        import asyncio

        asyncio.run(run_test())
