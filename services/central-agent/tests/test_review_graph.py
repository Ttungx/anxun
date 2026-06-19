import sys
from pathlib import Path
import os
import sqlite3
import tempfile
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

    def append_timeline_entry(self, case_id: str, entry_type: str, payload: dict) -> None:
        self.timeline.append(
            {
                "case_id": case_id,
                "entry_type": entry_type,
                "payload": dict(payload),
            }
        )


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


class ReviewGraphRuntimeParityTests(unittest.IsolatedAsyncioTestCase):
    async def test_langgraph_runtime_matches_legacy_request_more_context_shape(self):
        from app.review_runtime import build_langgraph_runtime, build_legacy_runtime

        class ExplodingLLMClient:
            async def analyze(self, *args, **kwargs):  # pragma: no cover
                raise AssertionError("LLM should not be called on request-more-context path")

        class FakeEdgeClient:
            def __init__(self) -> None:
                self.requested: list[dict] = []
                self.dispatched: list[dict] = []

            async def request_context(
                self, *, edge_id: str, event_id: str, evidence_id: str, level: str
            ) -> dict:
                self.requested.append(
                    {
                        "edge_id": edge_id,
                        "event_id": event_id,
                        "evidence_id": evidence_id,
                        "level": level,
                    }
                )
                return {"ok": True, "level": level}

            async def dispatch_action(
                self,
                *,
                edge_id: str,
                action_type: str,
                case_id: str,
                event_id: str,
                payload: dict,
            ) -> dict:
                self.dispatched.append(
                    {
                        "edge_id": edge_id,
                        "action_type": action_type,
                        "case_id": case_id,
                        "event_id": event_id,
                        "payload": dict(payload),
                    }
                )
                return {"ok": True, "action_type": action_type}

        llm_client = ExplodingLLMClient()

        key = "CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"
        original_checkpoint_env = os.environ.get(key)
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                os.environ[key] = str(Path(tmpdir) / "central-agent-review-checkpoints.db")

                legacy_store = FakeStore()
                legacy_edge_client = FakeEdgeClient()
                legacy = build_legacy_runtime(
                    store=legacy_store,
                    llm_client=llm_client,
                    edge_client=legacy_edge_client,
                )

                legacy_result = await legacy.review_case("case-001")
                self.assertEqual(legacy_result["decision"], "request_more_context")
                self.assertIn("context", legacy_result)

                langgraph_store = FakeStore()
                langgraph_edge_client = FakeEdgeClient()
                langgraph = build_langgraph_runtime(
                    store=langgraph_store,
                    llm_client=llm_client,
                    edge_client=langgraph_edge_client,
                )

                langgraph_result = await langgraph.review_case("case-001")
                self.assertEqual(langgraph_result["case_id"], "case-001")
                self.assertEqual(langgraph_result["decision"], "request_more_context")
                self.assertIn("context", langgraph_result)
        finally:
            if original_checkpoint_env is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original_checkpoint_env

        self.assertEqual(os.environ.get(key), original_checkpoint_env)


class ReviewGraphCheckpointIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_langgraph_review_same_case_does_not_reuse_checkpointed_final_review(self):
        from app.review_runtime import build_langgraph_runtime

        class ExplodingLLMClient:
            async def analyze(self, *args, **kwargs):  # pragma: no cover
                raise AssertionError("LLM should not be called on request-more-context path")

        class CountingEdgeClient:
            def __init__(self) -> None:
                self.request_context_calls: int = 0
                self.dispatch_action_calls: int = 0

            async def request_context(
                self, *, edge_id: str, event_id: str, evidence_id: str, level: str
            ) -> dict:
                self.request_context_calls += 1
                return {
                    "ok": True,
                    "call": self.request_context_calls,
                    "edge_id": edge_id,
                    "event_id": event_id,
                    "evidence_id": evidence_id,
                    "level": level,
                }

            async def dispatch_action(
                self,
                *,
                edge_id: str,
                action_type: str,
                case_id: str,
                event_id: str,
                payload: dict,
            ) -> dict:
                self.dispatch_action_calls += 1
                return {"ok": True, "call": self.dispatch_action_calls, "action_type": action_type}

        llm_client = ExplodingLLMClient()

        key = "CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"
        original_checkpoint_env = os.environ.get(key)
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                checkpoint_path = Path(tmpdir) / "central-agent-review-checkpoints.db"
                os.environ[key] = str(checkpoint_path)

                store = FakeStore()
                edge_client = CountingEdgeClient()
                runtime = build_langgraph_runtime(store=store, llm_client=llm_client, edge_client=edge_client)

                first = await runtime.review_case("case-001")
                self.assertEqual(first["decision"], "request_more_context")
                self.assertEqual(first["context"]["call"], 1)
                self.assertEqual(edge_client.request_context_calls, 1)
                self.assertEqual(edge_client.dispatch_action_calls, 1)

                # Simulate a subsequent request for the same case where we still want a fresh
                # execution (and therefore a new LangGraph thread) even though we are using the
                # same sqlite checkpoint database.
                store.timeline.clear()

                second = await runtime.review_case("case-001")
                self.assertEqual(second["decision"], "request_more_context")
                self.assertEqual(second["context"]["call"], 2)
                self.assertEqual(edge_client.request_context_calls, 2)
                self.assertEqual(edge_client.dispatch_action_calls, 2)

                # Enforce per-invocation thread_id uniqueness: checkpoints must not all be stored
                # under a stable thread_id for the case.
                con = sqlite3.connect(checkpoint_path)
                try:
                    thread_ids = {
                        row[0]
                        for row in con.execute("select distinct thread_id from checkpoints").fetchall()
                    }
                finally:
                    con.close()
                self.assertGreaterEqual(len(thread_ids), 2)
                for thread_id in thread_ids:
                    self.assertTrue(thread_id.startswith("case-review:case-001:"))
        finally:
            if original_checkpoint_env is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original_checkpoint_env


class ReviewGraphPendingEdgeActionTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_more_context_clears_pending_edge_action(self):
        from app.workflows.review_nodes import request_context

        class FakeEdgeClient:
            async def request_context(
                self, *, edge_id: str, event_id: str, evidence_id: str, level: str
            ) -> dict:
                return {"ok": True}

            async def dispatch_action(
                self,
                *,
                edge_id: str,
                action_type: str,
                case_id: str,
                event_id: str,
                payload: dict,
            ) -> dict:
                return {"ok": True}

        store = FakeStore()
        deps = SimpleNamespace(store=store, edge_client=FakeEdgeClient())
        state = {
            "case_id": "case-001",
            "primary_event": store._events[0],
            "pending_edge_action": {"action_type": "track_entity", "payload": {"entity": "1.2.3.4"}},
        }

        updated = await request_context(state, deps)

        self.assertEqual(updated["final_review"]["decision"], "request_more_context")
        # Must be explicitly cleared to avoid stale checkpoint/resume dispatch.
        self.assertIsNone(updated.get("pending_edge_action"))
