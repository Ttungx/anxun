"""Case view bundle 组装与 review 路径集成测试。

对应实现计划 Task 3。验收点：
- ``build_case_view_bundle`` 以 deterministic 规则构建，不依赖 prompt 拼接顺序。
- review 路径只消费结构化 CaseViewBundle（不再裸传全量 events）。
- 后到事件能推动 case view 更新（timeline / current_event 反映新事件）。
- 输入规模受控：recent_timeline 与 recalled_evidence 均受 top-K 限制。
- 召回降级时 bundle 仍可构建，retrieval_meta 标记 degraded。
"""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def _iso(minutes_ago: int = 0) -> str:
    ts = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return ts.isoformat(timespec="microseconds")


def _event_payload(
    *,
    event_id: str,
    edge_id: str = "edge-a",
    session_id: str | None = None,
    host_id: str | None = None,
    dst_ip: str | None = None,
    iocs: list[str] | None = None,
    edge_label: str = "C2 Beacon",
    case_id: str | None = None,
    minutes_ago: int = 0,
) -> dict:
    identity: dict = {}
    if host_id:
        identity["host_id"] = host_id
    flow_summary: dict = {"protocol": "TCP", "dst_port": 443}
    if dst_ip:
        flow_summary["dst_ip"] = dst_ip
    payload = {
        "event_id": event_id,
        "edge_id": edge_id,
        "flow_id": f"flow-{event_id}",
        "session_id": session_id or f"session-{event_id}",
        "reported_at": _iso(minutes_ago),
        "event": {
            "identity": identity,
            "flow_summary": flow_summary,
            "edge_assessment": {"edge_label": edge_label, "edge_confidence": 0.8},
            "lightweight_evidence": {"iocs": iocs or []},
            "retrieval_handle": {"evidence_id": f"evidence-{event_id}"},
        },
    }
    if case_id is not None:
        payload["case_id"] = case_id
    return payload


class _BundleTestCase(unittest.TestCase):
    """共享 setUp：建一个独立 ReportStore，并按需 import app.main。"""

    def setUp(self):
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "central.db"
        os.environ["CENTRAL_AGENT_DB_PATH"] = str(self.db_path)
        sys.modules.pop("app.main", None)
        self.main = importlib.import_module("app.main")
        # 用独立 store 覆盖模块级 store，避免污染。
        from app.storage import ReportStore

        self.store = ReportStore(str(self.db_path))
        self.store.initialize()
        self.main.store = self.store

    def tearDown(self):
        sys.modules.pop("app.main", None)
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        self.tmpdir.cleanup()


class BuildCaseViewBundleTests(_BundleTestCase):
    def test_bundle_has_case_header_with_core_fields(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a", host_id="host-X"))
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        header = bundle.case_header
        self.assertEqual(header["case_id"], stored["case_id"])
        self.assertEqual(header["primary_event_id"], "event-a")
        self.assertEqual(header["status"], "new")
        self.assertEqual(header["priority"], "medium")
        self.assertIn("edge-a", header["edge_ids"])
        self.assertIn("opened_at", header)
        self.assertIn("updated_at", header)

    def test_current_event_is_primary_event_compact_payload(self):
        stored = self.store.insert_event(
            _event_payload(event_id="event-primary", host_id="host-X", dst_ip="1.2.3.4")
        )
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        current = bundle.current_event
        self.assertEqual(current["identity"]["host_id"], "host-X")
        self.assertEqual(current["flow_summary"]["dst_ip"], "1.2.3.4")
        self.assertEqual(current["edge_assessment"]["edge_label"], "C2 Beacon")
        self.assertIn("retrieval_handle", current)

    def test_correlation_summary_comes_from_store(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a", host_id="host-X"))
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        self.assertIsInstance(bundle.correlation_summary, dict)
        self.assertIn("edge_ids", bundle.correlation_summary)

    def test_recent_timeline_is_top_k_limited(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a", minutes_ago=60))
        # 追加多条 timeline 条目。
        for i in range(15):
            self.store.append_timeline_entry(
                stored["case_id"],
                "observation_note",
                {"note": f"note-{i}", "index": i},
            )
        bundle = self.main.build_case_view_bundle(
            self.store, stored["case_id"], timeline_limit=5
        )

        self.assertLessEqual(len(bundle.recent_timeline), 5)
        for entry in bundle.recent_timeline:
            self.assertIn("entry_type", entry)
            self.assertIn("created_at", entry)

    def test_recent_timeline_excludes_raw_large_payload(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a"))
        big_payload = {"blob": "x" * 5000, "nested": {"deep": "y" * 2000}}
        self.store.append_timeline_entry(stored["case_id"], "observation_note", big_payload)
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        for entry in bundle.recent_timeline:
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                continue
            for value in payload.values():
                if isinstance(value, str):
                    self.assertLess(len(value), 1000)

    def test_recalled_evidence_excludes_current_case(self):
        # 当前案件
        stored = self.store.insert_event(
            _event_payload(event_id="event-current", host_id="host-shared", minutes_ago=5)
        )
        # 另一案件，共享 host_id
        self.store.insert_event(
            _event_payload(event_id="event-other", host_id="host-shared", minutes_ago=60)
        )
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        for ev in bundle.recalled_evidence:
            self.assertNotEqual(ev.case_id, stored["case_id"])

    def test_related_cases_derived_from_recalled_evidence(self):
        stored = self.store.insert_event(
            _event_payload(event_id="event-current", host_id="host-shared", minutes_ago=5)
        )
        self.store.insert_event(
            _event_payload(event_id="event-other", host_id="host-shared", minutes_ago=60)
        )
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])

        related_case_ids = {item["case_id"] for item in bundle.related_cases}
        recalled_case_ids = {ev.case_id for ev in bundle.recalled_evidence}
        self.assertEqual(related_case_ids, recalled_case_ids)

    def test_recalled_evidence_respects_top_k(self):
        stored = self.store.insert_event(
            _event_payload(event_id="event-current", dst_ip="9.9.9.9", minutes_ago=1)
        )
        # 多个不同案件共享 dst_ip
        for i in range(8):
            self.store.insert_event(
                _event_payload(
                    event_id=f"event-old-{i}",
                    edge_id=f"edge-{i}",
                    dst_ip="9.9.9.9",
                    minutes_ago=60 + i,
                )
            )
        bundle = self.main.build_case_view_bundle(
            self.store, stored["case_id"], recall_top_k=3
        )
        self.assertLessEqual(len(bundle.recalled_evidence), 3)

    def test_retrieval_meta_marks_degraded_on_recall_failure(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a"))

        broken_store = type("BrokenStore", (), {})()
        broken_store.get_case = lambda case_id: self.store.get_case(case_id)
        broken_store.list_case_events = lambda case_id: self.store.list_case_events(case_id)
        broken_store.build_correlation_summary = lambda case_id: {}
        broken_store.list_case_timeline = lambda case_id, limit=200: []
        broken_store.recall_strong_rule_candidates = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("boom")
        )
        broken_store.recall_behavior_candidates = lambda *a, **k: []

        bundle = self.main.build_case_view_bundle(broken_store, stored["case_id"])

        self.assertTrue(bundle.retrieval_meta.get("degraded"))
        self.assertEqual(bundle.recalled_evidence, [])
        self.assertEqual(bundle.related_cases, [])

    def test_bundle_is_deterministic_for_same_store_state(self):
        stored = self.store.insert_event(
            _event_payload(event_id="event-a", host_id="host-X", dst_ip="1.1.1.1")
        )
        bundle1 = self.main.build_case_view_bundle(self.store, stored["case_id"])
        bundle2 = self.main.build_case_view_bundle(self.store, stored["case_id"])

        self.assertEqual(bundle1.case_id, bundle2.case_id)
        self.assertEqual(bundle1.case_header, bundle2.case_header)
        self.assertEqual(bundle1.current_event, bundle2.current_event)
        self.assertEqual(bundle1.correlation_summary, bundle2.correlation_summary)
        self.assertEqual(
            [e.entry for e in []] or len(bundle1.recent_timeline), len(bundle2.recent_timeline)
        )
        # recalled_evidence: same case_ids / reasons (confidence deterministic)
        reasons1 = sorted(ev.recall_reason for ev in bundle1.recalled_evidence)
        reasons2 = sorted(ev.recall_reason for ev in bundle2.recalled_evidence)
        self.assertEqual(reasons1, reasons2)

    def test_bundle_version_is_case_view_v1(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a"))
        bundle = self.main.build_case_view_bundle(self.store, stored["case_id"])
        self.assertEqual(bundle.bundle_version, "case-view/v1")

    def test_later_event_updates_case_view_timeline(self):
        stored = self.store.insert_event(_event_payload(event_id="event-a", minutes_ago=30))
        bundle_before = self.main.build_case_view_bundle(self.store, stored["case_id"])
        before_count = len(bundle_before.recent_timeline)

        # 后到事件加入同一案件
        self.store.insert_event(
            _event_payload(
                event_id="event-b", case_id=stored["case_id"], minutes_ago=5
            )
        )
        bundle_after = self.main.build_case_view_bundle(self.store, stored["case_id"])

        self.assertGreater(len(bundle_after.recent_timeline), before_count)
        types_after = {e["entry_type"] for e in bundle_after.recent_timeline}
        self.assertIn("event_ingested", types_after)

    def test_raises_when_case_not_found(self):
        with self.assertRaises(ValueError):
            self.main.build_case_view_bundle(self.store, "nonexistent-case")

    def test_raises_when_case_has_no_events(self):
        # 直接建一个空案件
        case_id = self.store.create_case(edge_ids=["edge-a"], primary_event_id="ghost")
        with self.assertRaises(ValueError):
            self.main.build_case_view_bundle(self.store, case_id)


class ReviewPathConsumesBundleTests(_BundleTestCase):
    """验证 review 路径只消费 CaseViewBundle，不再裸传全量 events。"""

    def test_review_passes_case_view_bundle_to_runner(self):
        stored = self.store.insert_event(
            _event_payload(event_id="event-a", host_id="host-X", edge_label="Botnet")
        )

        captured: dict = {}

        async def fake_run(intent, payload, *, case_id=None):
            captured["intent"] = intent
            captured["payload"] = payload
            captured["case_id"] = case_id
            from app.agent.result import AgentResult

            return AgentResult(
                intent=intent,
                decision=None,
                final_label=None,
                confidence=None,
                reason="ok",
                reasoning_trace=[
                    {
                        "step": 1,
                        "tool": "resolve_case",
                        "arguments": {
                            "case_id": case_id,
                            "final_label": "Botnet",
                            "confidence": 0.92,
                            "reason": "confirmed by bundle",
                        },
                        "finding": {"status": "resolved"},
                    }
                ],
                analysis={},
                context_budget_used=0,
                iterations=1,
                degraded=False,
                model="mock",
            )

        mock_runner = type("MockRunner", (), {})()
        mock_runner.run = fake_run
        with patch.object(self.main, "get_runner", return_value=mock_runner):
            import asyncio

            result = asyncio.run(self.main.review_case_with_runner(stored["case_id"]))

        # runner 收到的是 bundle 结构，而非裸 events 列表
        payload = captured["payload"]
        self.assertIn("case_header", payload)
        self.assertIn("current_event", payload)
        self.assertIn("correlation_summary", payload)
        self.assertIn("recent_timeline", payload)
        self.assertIn("recalled_evidence", payload)
        self.assertIn("retrieval_meta", payload)
        self.assertEqual(payload.get("bundle_version"), "case-view/v1")
        # 不应再裸传全量 events
        self.assertNotIn("events", payload)

        self.assertEqual(result["decision"], "confirm")
        self.assertEqual(result["final_label"], "Botnet")
