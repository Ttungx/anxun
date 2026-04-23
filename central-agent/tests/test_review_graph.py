import sys
from pathlib import Path
import unittest
from types import SimpleNamespace

# `python -m unittest central-agent.tests...` is invoked from repo root in this repo.
# Ensure `central-agent/` is on sys.path so `import app.*` works.
_CENTRAL_AGENT_ROOT = Path(__file__).resolve().parents[1]
if str(_CENTRAL_AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_CENTRAL_AGENT_ROOT))


class FakeStore:
    def __init__(self) -> None:
        self.timeline: list[dict] = []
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
                    "edge_assessment": {"edge_label": "Unknown", "edge_confidence": 0.42},
                    "lightweight_evidence": {},
                    "retrieval_handle": {
                        "evidence_id": "evidence-001",
                        "available_levels": ["summary", "full"],
                    },
                },
            }
        ]

    def get_case(self, case_id: str) -> dict | None:
        return dict(self._case) if case_id == self._case["case_id"] else None

    def list_case_events(self, case_id: str, limit: int = 100) -> list[dict]:
        if case_id != self._case["case_id"]:
            return []
        return [dict(item) for item in self._events[:limit]]

    def build_correlation_summary(self, case_id: str) -> dict:
        return {"case_id": case_id, "event_count": len(self._events), "edge_ids": ["edge-a"]}

    def list_case_timeline(self, case_id: str, limit: int = 200) -> list[dict]:
        return list(self.timeline[-limit:])


class ReviewGraphNodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_load_case_snapshot_populates_case_event_and_correlation(self):
        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        deps = SimpleNamespace(store=store)
        state = {"case_id": "case-001"}

        updated = await load_case_snapshot(state, deps)

        self.assertEqual(updated["case_snapshot"]["case_id"], "case-001")
        self.assertEqual(updated["correlation"]["case_id"], "case-001")
        self.assertTrue(updated["events"])
        self.assertEqual(updated["primary_event"]["event_id"], "event-001")
        self.assertEqual(updated["edge_label"], "Unknown")
        self.assertTrue(updated["retrieval_ready"])
        self.assertFalse(updated["context_pending"])

    async def test_load_case_snapshot_sets_context_pending_when_request_exists(self):
        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        store.timeline.append(
            {
                "entry_type": "context_requested",
                "payload": {"event_id": "event-001", "evidence_id": "evidence-001"},
            }
        )
        deps = SimpleNamespace(store=store)

        updated = await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertTrue(updated["context_pending"])

    def test_evaluate_context_need_routes_to_request_context(self):
        from app.workflows.review_nodes import evaluate_context_need

        deps = SimpleNamespace(store=FakeStore())
        state = {
            "edge_label": "Unknown",
            "retrieval_ready": True,
            "context_pending": False,
        }

        updated = evaluate_context_need(state, deps)

        self.assertEqual(updated["decision"], "request_more_context")

    def test_evaluate_context_need_sets_explicit_continue_decision(self):
        from app.workflows.review_nodes import evaluate_context_need

        deps = SimpleNamespace(store=FakeStore())
        state = {
            "edge_label": "Unknown",
            "retrieval_ready": False,
            "context_pending": False,
        }

        updated = evaluate_context_need(state, deps)

        self.assertEqual(updated["decision"], "continue_review")

    async def test_load_case_snapshot_raises_when_case_missing(self):
        from fastapi import HTTPException

        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        deps = SimpleNamespace(store=store)

        with self.assertRaises(HTTPException) as ctx:
            await load_case_snapshot({"case_id": "case-does-not-exist"}, deps)

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(
            ctx.exception.detail,
            {
                "error_code": "CASE_NOT_FOUND",
                "message": "Case `case-does-not-exist` does not exist.",
            },
        )

    async def test_load_case_snapshot_raises_when_case_has_no_events(self):
        from fastapi import HTTPException

        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        store._events = []
        deps = SimpleNamespace(store=store)

        with self.assertRaises(HTTPException) as ctx:
            await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(
            ctx.exception.detail,
            {
                "error_code": "CASE_EVENTS_NOT_FOUND",
                "message": "Case `case-001` has no events to review.",
            },
        )

    async def test_context_pending_cleared_by_context_received_reverse_order_fallback(self):
        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        # Reverse-chronological input: newest first.
        store.timeline = [
            {"entry_type": "context_received", "payload": {}},
            {
                "entry_type": "context_requested",
                "payload": {"event_id": "event-001", "evidence_id": "evidence-001"},
            },
        ]
        deps = SimpleNamespace(store=store)

        updated = await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertFalse(updated["context_pending"])

    async def test_context_pending_cleared_by_context_attached_reverse_order_fallback(self):
        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        # Reverse-chronological input: newest first.
        store.timeline = [
            {"entry_type": "context_attached", "payload": {}},
            {
                "entry_type": "context_requested",
                "payload": {"event_id": "event-001", "evidence_id": "evidence-001"},
            },
        ]
        deps = SimpleNamespace(store=store)

        updated = await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertFalse(updated["context_pending"])

    async def test_context_pending_uses_has_pending_context_request_adapter(self):
        from app.workflows.review_nodes import load_case_snapshot

        class AdapterStore(FakeStore):
            def __init__(self) -> None:
                super().__init__()
                self.called: list[tuple[str, str, str]] = []

            def has_pending_context_request(
                self,
                case_id: str,
                *,
                event_id: str,
                evidence_id: str,
            ) -> bool:
                self.called.append((case_id, event_id, evidence_id))
                return True

        store = AdapterStore()
        deps = SimpleNamespace(store=store)

        updated = await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertTrue(updated["context_pending"])
        self.assertEqual(store.called, [("case-001", "event-001", "evidence-001")])

    async def test_context_pending_cleared_when_request_is_dated_but_clearing_event_is_undated(self):
        from app.workflows.review_nodes import load_case_snapshot

        store = FakeStore()
        store.timeline = [
            {
                "entry_type": "context_requested",
                "created_at": "2026-04-23T10:00:00Z",
                "payload": {"event_id": "event-001", "evidence_id": "evidence-001"},
            },
            {"entry_type": "context_received", "payload": {}},
        ]
        deps = SimpleNamespace(store=store)

        updated = await load_case_snapshot({"case_id": "case-001"}, deps)

        self.assertFalse(updated["context_pending"])
