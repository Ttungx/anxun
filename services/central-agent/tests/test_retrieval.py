from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from app.memory_schema import (
    ATTACH_DECISION,
    ISOLATE_DECISION,
    LINK_DECISION,
    MERGE_DECISION,
    MERGE_CONFIDENCE_THRESHOLD,
    CaseAssignmentDecision,
    MemoryFingerprint,
    RelationRecord,
    RelationType,
    extract_memory_fingerprint,
)
from app.retrieval import (
    RecallResult,
    decide_assignment,
    extract_behavior_signature,
    recall_and_decide,
    recall_candidates,
    record_assignment_decision,
)
from app.storage import ReportStore


def _iso(minutes_ago: int = 0) -> str:
    ts = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return ts.isoformat(timespec="microseconds")


def _payload(
    *,
    event_id: str,
    edge_id: str = "edge-a",
    session_id: str | None = None,
    host_id: str | None = None,
    asset_id: str | None = None,
    user_id: str | None = None,
    src_ip: str | None = None,
    dst_ip: str | None = None,
    domain: str | None = None,
    iocs: list[str] | None = None,
    edge_label: str = "C2 Beacon",
    protocol: str | None = "TCP",
    port: int | None = 443,
    case_id: str | None = None,
    minutes_ago: int = 0,
) -> dict:
    identity: dict = {}
    if host_id:
        identity["host_id"] = host_id
    if asset_id:
        identity["asset_id"] = asset_id
    if user_id:
        identity["user_id"] = user_id
    flow_summary: dict = {}
    if src_ip:
        flow_summary["src_ip"] = src_ip
    if dst_ip:
        flow_summary["dst_ip"] = dst_ip
    if domain:
        flow_summary["domain"] = domain
    if protocol:
        flow_summary["protocol"] = protocol
    if port:
        flow_summary["dst_port"] = port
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
        },
    }
    if case_id is not None:
        payload["case_id"] = case_id
    return payload


def _fingerprint(payload: dict) -> MemoryFingerprint:
    return extract_memory_fingerprint(
        event_id=payload["event_id"],
        edge_id=payload["edge_id"],
        flow_id=payload["flow_id"],
        session_id=payload["session_id"],
        event_payload=payload["event"],
    )


# ---------------------------------------------------------------------------
# 强规则召回 — 使用真实 ReportStore
# ---------------------------------------------------------------------------


class StrongRuleRecallStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_recalls_historical_event_by_shared_host_id(self):
        historical = _payload(event_id="event-old", host_id="host-X", minutes_ago=60)
        inserted = self.store.insert_event(historical)
        new_event = _payload(event_id="event-new", host_id="host-X")

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
        )

        self.assertIsInstance(result, RecallResult)
        self.assertFalse(result.degraded)
        self.assertEqual(len(result.evidence), 1)
        recalled = result.evidence[0]
        self.assertEqual(recalled.event_id, "event-old")
        self.assertEqual(recalled.case_id, inserted["case_id"])
        self.assertIn("host_id", recalled.recall_reason)
        self.assertIn("host-X", recalled.recall_reason)
        self.assertEqual(recalled.recall_priority, 1)

    def test_recalls_historical_event_by_shared_dst_ip(self):
        self.store.insert_event(_payload(event_id="event-old", dst_ip="1.1.1.1", minutes_ago=60))
        new_event = _payload(event_id="event-new", dst_ip="1.1.1.1")

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
        )

        self.assertEqual(len(result.evidence), 1)
        self.assertIn("dst_ip", result.evidence[0].recall_reason)

    def test_recalls_historical_event_by_shared_ioc(self):
        self.store.insert_event(_payload(
            event_id="event-old",
            iocs=["evil-hash-abc"],
            minutes_ago=60,
        ))
        new_event = _payload(event_id="event-new", iocs=["evil-hash-abc"])

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
        )

        self.assertEqual(len(result.evidence), 1)
        self.assertIn("ioc", result.evidence[0].recall_reason)
        self.assertIn("evil-hash-abc", result.evidence[0].recall_reason)

    def test_exclude_event_id_prevents_self_recall(self):
        # Insert event; then recall with its own ID excluded — must not return itself.
        event = _payload(event_id="event-x", host_id="host-X")
        self.store.insert_event(event)

        result = recall_candidates(
            self.store,
            _fingerprint(event),
            top_k=10,
            exclude_event_id="event-x",
        )
        self.assertEqual(result.evidence, [])

    def test_top_k_limit_respected(self):
        # Insert 5 historical events sharing the same host_id.
        for i in range(5):
            self.store.insert_event(_payload(
                event_id=f"event-old-{i}",
                host_id="host-shared",
                minutes_ago=60 + i,
            ))
        new_event = _payload(event_id="event-new", host_id="host-shared")

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=3,
            exclude_event_id="event-new",
        )
        self.assertEqual(len(result.evidence), 3)

    def test_no_match_returns_empty_not_degraded(self):
        self.store.insert_event(_payload(event_id="event-old", host_id="host-other", minutes_ago=60))
        new_event = _payload(event_id="event-new", host_id="host-different")

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
        )
        self.assertEqual(result.evidence, [])
        self.assertFalse(result.degraded)

    def test_recall_groups_by_case_id_deduplicating_events(self):
        # Two events in the same case sharing host_id with new event.
        first = self.store.insert_event(_payload(
            event_id="event-a",
            host_id="host-X",
            minutes_ago=120,
        ))
        self.store.insert_event(_payload(
            event_id="event-b",
            host_id="host-X",
            case_id=first["case_id"],
            minutes_ago=60,
        ))
        new_event = _payload(event_id="event-new", host_id="host-X")

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
        )
        # Should deduplicate by case_id — one recalled evidence per case.
        case_ids = {ev.case_id for ev in result.evidence}
        self.assertEqual(case_ids, {first["case_id"]})


# ---------------------------------------------------------------------------
# 行为召回 — 同 label + 同 protocol/port
# ---------------------------------------------------------------------------


class BehaviorRecallTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_recalls_by_behavior_signature_label_plus_protocol(self):
        # Same label + same protocol/port, but no shared identity/ip/ioc.
        self.store.insert_event(_payload(
            event_id="event-old",
            edge_label="C2 Beacon",
            protocol="TCP",
            port=443,
            host_id="host-old",
            dst_ip="9.9.9.9",
            minutes_ago=60,
        ))
        new_event = _payload(
            event_id="event-new",
            edge_label="C2 Beacon",
            protocol="TCP",
            port=443,
            host_id="host-new",
            dst_ip="8.8.8.8",
        )

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
            behavior_signature=extract_behavior_signature(new_event["event"]),
        )
        # Behavior match should appear (priority 2) since strong-rule found nothing.
        behavior_matches = [ev for ev in result.evidence if ev.recall_priority == 2]
        self.assertEqual(len(behavior_matches), 1)
        self.assertIn("behavior", behavior_matches[0].recall_reason)

    def test_behavior_recall_ranked_below_strong_rule(self):
        # One event shares host_id (strong), another shares only behavior.
        self.store.insert_event(_payload(
            event_id="event-strong",
            host_id="host-shared",
            edge_label="C2 Beacon",
            protocol="TCP",
            port=443,
            minutes_ago=60,
        ))
        self.store.insert_event(_payload(
            event_id="event-behavior",
            host_id="host-other",
            edge_label="C2 Beacon",
            protocol="TCP",
            port=443,
            minutes_ago=30,
        ))
        new_event = _payload(
            event_id="event-new",
            host_id="host-shared",
            edge_label="C2 Beacon",
            protocol="TCP",
            port=443,
        )

        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            exclude_event_id="event-new",
            behavior_signature=extract_behavior_signature(new_event["event"]),
        )
        # Strong-rule match must rank higher (lower priority number).
        priorities = [ev.recall_priority for ev in result.evidence]
        self.assertEqual(priorities[0], 1)
        self.assertIn(2, priorities)


# ---------------------------------------------------------------------------
# 决策逻辑 — attach / link / merge / isolate
# ---------------------------------------------------------------------------


class DecisionLogicTests(unittest.TestCase):
    def test_isolate_when_no_candidates(self):
        fp = _fingerprint(_payload(event_id="event-new"))
        decision = decide_assignment([], fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        self.assertEqual(decision.decision, ISOLATE_DECISION)
        self.assertIsNone(decision.target_case_id)
        self.assertEqual(decision.relation_records, [])

    def test_attach_when_shared_identity(self):
        from app.memory_schema import RecalledEvidence
        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        recalled = [
            RecalledEvidence(
                case_id="case-existing",
                event_id="event-old",
                edge_id="edge-a",
                reported_at=_iso(60),
                recall_reason="shared_identity:host_id:host-X",
                recall_priority=1,
                signal_summary={"host_id": "host-X", "edge_label": "C2 Beacon"},
                confidence=0.8,
            )
        ]
        decision = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        self.assertEqual(decision.decision, ATTACH_DECISION)
        self.assertEqual(decision.target_case_id, "case-existing")
        self.assertGreater(decision.confidence, 0.0)
        # Attach must record at least one relation edge.
        self.assertTrue(all(r.relation_type == RelationType.SHARED_IDENTITY.value for r in decision.relation_records))

    def test_link_when_only_shared_dst_ip(self):
        from app.memory_schema import RecalledEvidence
        fp = _fingerprint(_payload(event_id="event-new", dst_ip="1.1.1.1"))
        recalled = [
            RecalledEvidence(
                case_id="case-related",
                event_id="event-old",
                edge_id="edge-b",
                reported_at=_iso(60),
                recall_reason="same_dst_ip:dst_ip:1.1.1.1",
                recall_priority=1,
                signal_summary={"dst_ip": "1.1.1.1", "edge_label": "C2 Beacon"},
                confidence=0.5,
            )
        ]
        decision = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        # dst_ip alone is weaker — should link, not attach.
        self.assertEqual(decision.decision, LINK_DECISION)
        self.assertEqual(decision.target_case_id, "case-related")
        self.assertTrue(
            all(r.relation_type == RelationType.SAME_DST_IP.value for r in decision.relation_records)
        )

    def test_merge_when_high_confidence_multiple_signals(self):
        from app.memory_schema import RecalledEvidence
        # Same session + same host + same IOC → high-confidence merge.
        fp = _fingerprint(_payload(
            event_id="event-new",
            session_id="session-shared",
            host_id="host-shared",
            iocs=["evil-hash"],
        ))
        recalled = [
            RecalledEvidence(
                case_id="case-existing",
                event_id="event-old",
                edge_id="edge-a",
                reported_at=_iso(60),
                recall_reason="shared_identity:host_id:host-shared;same_session:session_id:session-shared;shared_ioc:ioc:evil-hash",
                recall_priority=1,
                signal_summary={
                    "host_id": "host-shared",
                    "session_id": "session-shared",
                    "ioc": "evil-hash",
                    "edge_label": "C2 Beacon",
                },
                confidence=0.95,
            )
        ]
        decision = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        self.assertEqual(decision.decision, MERGE_DECISION)
        self.assertEqual(decision.target_case_id, "case-existing")
        self.assertGreaterEqual(decision.confidence, MERGE_CONFIDENCE_THRESHOLD)

    def test_merge_downgrades_to_attach_below_threshold(self):
        from app.memory_schema import RecalledEvidence
        # Multiple signals but low confidence — should NOT merge.
        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        recalled = [
            RecalledEvidence(
                case_id="case-existing",
                event_id="event-old",
                edge_id="edge-a",
                reported_at=_iso(60),
                recall_reason="shared_identity:host_id:host-X",
                recall_priority=1,
                signal_summary={"host_id": "host-X"},
                confidence=0.6,
            )
        ]
        decision = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        self.assertEqual(decision.decision, ATTACH_DECISION)
        self.assertLess(decision.confidence, MERGE_CONFIDENCE_THRESHOLD)

    def test_decision_is_deterministic_for_same_input(self):
        from app.memory_schema import RecalledEvidence
        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        recalled = [
            RecalledEvidence(
                case_id="case-existing",
                event_id="event-old",
                edge_id="edge-a",
                reported_at=_iso(60),
                recall_reason="shared_identity:host_id:host-X",
                recall_priority=1,
                signal_summary={"host_id": "host-X"},
                confidence=0.8,
            )
        ]
        d1 = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        d2 = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        # Decision logic is deterministic; only relation_id (uuid) differs between calls.
        self.assertEqual(d1.decision, d2.decision)
        self.assertEqual(d1.target_case_id, d2.target_case_id)
        self.assertEqual(d1.confidence, d2.confidence)
        self.assertEqual(d1.explanation, d2.explanation)
        self.assertEqual(d1.evidence_paths, d2.evidence_paths)
        self.assertEqual(len(d1.relation_records), len(d2.relation_records))
        for r1, r2 in zip(d1.relation_records, d2.relation_records):
            self.assertEqual(r1.relation_type, r2.relation_type)
            self.assertEqual(r1.source_id, r2.source_id)
            self.assertEqual(r1.target_id, r2.target_id)
            self.assertEqual(r1.confidence, r2.confidence)
            self.assertEqual(r1.evidence_paths, r2.evidence_paths)
            self.assertEqual(r1.explanation, r2.explanation)

    def test_explanation_references_evidence_paths(self):
        from app.memory_schema import RecalledEvidence
        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        recalled = [
            RecalledEvidence(
                case_id="case-existing",
                event_id="event-old",
                edge_id="edge-a",
                reported_at=_iso(60),
                recall_reason="shared_identity:host_id:host-X",
                recall_priority=1,
                signal_summary={"host_id": "host-X"},
                confidence=0.8,
            )
        ]
        decision = decide_assignment(recalled, fp, merge_threshold=MERGE_CONFIDENCE_THRESHOLD)
        self.assertTrue(decision.explanation)
        self.assertTrue(decision.evidence_paths)
        # Explanation should reference the matched signal type.
        self.assertIn("host_id", decision.explanation.lower())


# ---------------------------------------------------------------------------
# recall_and_decide 端到端
# ---------------------------------------------------------------------------


class RecallAndDecideIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_end_to_end_attach_flow(self):
        # Insert a historical event with host_id.
        historical = self.store.insert_event(_payload(
            event_id="event-old",
            host_id="host-X",
            minutes_ago=60,
        ))
        new_event = _payload(event_id="event-new", host_id="host-X")

        decision, recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            merge_threshold=MERGE_CONFIDENCE_THRESHOLD,
        )
        self.assertEqual(decision.decision, ATTACH_DECISION)
        self.assertEqual(decision.target_case_id, historical["case_id"])
        self.assertEqual(len(recalled), 1)
        self.assertFalse(meta["degraded"])

    def test_end_to_end_isolate_flow(self):
        self.store.insert_event(_payload(
            event_id="event-old",
            host_id="host-other",
            minutes_ago=60,
        ))
        new_event = _payload(event_id="event-new", host_id="host-different")

        decision, recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_event),
            top_k=10,
            merge_threshold=MERGE_CONFIDENCE_THRESHOLD,
        )
        self.assertEqual(decision.decision, ISOLATE_DECISION)
        self.assertIsNone(decision.target_case_id)
        self.assertEqual(recalled, [])
        self.assertFalse(meta["degraded"])


# ---------------------------------------------------------------------------
# 降级路径 — store 异常不应阻塞 ingest
# ---------------------------------------------------------------------------


class DegradedPathTests(unittest.TestCase):
    def test_recall_returns_degraded_when_store_raises(self):
        store = Mock()
        store.recall_strong_rule_candidates.side_effect = RuntimeError("db busy")
        store.recall_behavior_candidates.return_value = []

        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        result = recall_candidates(
            store,
            fp,
            top_k=10,
            exclude_event_id="event-new",
        )
        self.assertTrue(result.degraded)
        self.assertEqual(result.evidence, [])
        self.assertIn("db busy", result.error)

    def test_recall_and_decide_returns_isolate_when_degraded(self):
        store = Mock()
        store.recall_strong_rule_candidates.side_effect = RuntimeError("db busy")
        store.recall_behavior_candidates.return_value = []

        fp = _fingerprint(_payload(event_id="event-new", host_id="host-X"))
        decision, recalled, meta = recall_and_decide(
            store,
            fp,
            top_k=10,
            merge_threshold=MERGE_CONFIDENCE_THRESHOLD,
        )
        # Degraded path must fall back to conservative isolate, NOT raise.
        self.assertEqual(decision.decision, ISOLATE_DECISION)
        self.assertTrue(meta["degraded"])


# ---------------------------------------------------------------------------
# 关系存储 — case_relations 表
# ---------------------------------------------------------------------------


class CaseRelationStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_insert_and_list_relation(self):
        from app.memory_schema import RelationRecord

        # Need cases to exist first (FK-like discipline).
        case_a = self.store.insert_event(_payload(event_id="ea", host_id="h1"))["case_id"]
        case_b = self.store.insert_event(_payload(event_id="eb", host_id="h2"))["case_id"]

        relation = RelationRecord(
            relation_id="rel-1",
            relation_type=RelationType.SHARED_IDENTITY.value,
            source_id=case_a,
            target_id=case_b,
            confidence=0.8,
            evidence_paths=["event.identity.host_id"],
            explanation="shared host_id",
            created_at=_iso(0),
        )
        self.store.insert_relation(relation.to_dict())

        listed = self.store.list_case_relations(case_a, limit=10)
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["relation_type"], "shared_identity")
        self.assertEqual(listed[0]["source_id"], case_a)
        self.assertEqual(listed[0]["target_id"], case_b)

        # Reverse direction lookup must also return it.
        listed_b = self.store.list_case_relations(case_b, limit=10)
        self.assertEqual(len(listed_b), 1)

    def test_list_relations_returns_empty_for_unknown_case(self):
        self.assertEqual(self.store.list_case_relations("case-nonexistent", limit=10), [])


# ---------------------------------------------------------------------------
# Task 4: record_assignment_decision — 审计回写、降级、失败隔离
# ---------------------------------------------------------------------------


class RecordAssignmentDecisionTests(unittest.TestCase):
    """Task 4: 关系回写审计 + 降级策略 + 失败隔离。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_writes_relation_edges_and_timeline_on_attach(self):
        """attach 决策：写关系边（source=event → target=历史 case）+ timeline 条目。"""
        historical = self.store.insert_event(
            _payload(event_id="event-old", host_id="host-X", minutes_ago=60)
        )
        historical_case = historical["case_id"]

        new_payload = _payload(event_id="event-new", host_id="host-X")
        stored = self.store.insert_event(new_payload)
        new_case = stored["case_id"]
        self.assertNotEqual(new_case, historical_case)

        decision, _recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_payload),
            exclude_event_id="event-new",
        )
        self.assertEqual(decision.decision, ATTACH_DECISION)

        summary = record_assignment_decision(
            self.store,
            case_id=new_case,
            event_id="event-new",
            decision=decision,
            retrieval_meta=meta,
        )
        self.assertEqual(summary["decision"], ATTACH_DECISION)
        self.assertFalse(summary["degraded"])
        self.assertGreaterEqual(summary["relations_written"], 1)

        # 关系边连接 event-new → historical_case，可在 historical_case 侧查到。
        relations = self.store.list_case_relations(historical_case, limit=20)
        self.assertTrue(
            any(r["source_id"] == "event-new" for r in relations),
            f"expected relation with source_id=event-new, got {relations}",
        )

        # timeline 在 new_case 上有 assignment_decision 条目。
        timeline = self.store.list_case_timeline(new_case, limit=50)
        decision_entries = [e for e in timeline if e["entry_type"] == "assignment_decision"]
        self.assertEqual(len(decision_entries), 1)
        entry = decision_entries[0]
        self.assertEqual(entry["payload"]["decision"], ATTACH_DECISION)
        self.assertEqual(entry["payload"]["event_id"], "event-new")
        self.assertEqual(entry["payload"]["target_case_id"], historical_case)
        self.assertFalse(entry["payload"]["degraded"])
        self.assertEqual(
            entry["payload"]["relations_written"],
            summary["relations_written"],
        )

    def test_degraded_skips_relations_but_writes_timeline(self):
        """降级路径：不写关系边，但仍写 timeline 并标记 degraded。"""
        new_payload = _payload(event_id="event-new", host_id="host-X")
        new_case = self.store.insert_event(new_payload)["case_id"]

        degraded_decision = CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id="event-new",
            confidence=0.0,
            explanation="degraded recall: simulated",
            evidence_paths=[],
            relation_records=[],
        )
        meta = {
            "degraded": True,
            "reason": "simulated db error",
            "top_k": 10,
            "priorities_used": [],
        }

        summary = record_assignment_decision(
            self.store,
            case_id=new_case,
            event_id="event-new",
            decision=degraded_decision,
            retrieval_meta=meta,
        )
        self.assertEqual(summary["decision"], ISOLATE_DECISION)
        self.assertTrue(summary["degraded"])
        self.assertEqual(summary["relations_written"], 0)

        # 无关系边。
        self.assertEqual(self.store.list_case_relations(new_case, limit=20), [])

        # timeline 仍有条目，且显式标记 degraded。
        timeline = self.store.list_case_timeline(new_case, limit=50)
        decision_entries = [e for e in timeline if e["entry_type"] == "assignment_decision"]
        self.assertEqual(len(decision_entries), 1)
        entry = decision_entries[0]
        self.assertTrue(entry["payload"]["degraded"])
        self.assertEqual(entry["payload"]["degraded_reason"], "simulated db error")
        self.assertEqual(entry["payload"]["relations_written"], 0)

    def test_isolate_decision_writes_timeline_without_relations(self):
        """非降级的 isolate 决策（无历史候选）：写 timeline，无关系边。"""
        new_payload = _payload(event_id="event-new", host_id="host-unique")
        new_case = self.store.insert_event(new_payload)["case_id"]

        decision, _recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_payload),
            exclude_event_id="event-new",
        )
        self.assertEqual(decision.decision, ISOLATE_DECISION)
        self.assertFalse(meta["degraded"])

        summary = record_assignment_decision(
            self.store,
            case_id=new_case,
            event_id="event-new",
            decision=decision,
            retrieval_meta=meta,
        )
        self.assertEqual(summary["decision"], ISOLATE_DECISION)
        self.assertEqual(summary["relations_written"], 0)

        timeline = self.store.list_case_timeline(new_case, limit=50)
        decision_entries = [e for e in timeline if e["entry_type"] == "assignment_decision"]
        self.assertEqual(len(decision_entries), 1)
        self.assertFalse(decision_entries[0]["payload"]["degraded"])

    def test_insert_relation_failure_isolated(self):
        """单条 insert_relation 失败不阻塞其余关系写回（失败隔离）。"""
        new_payload = _payload(event_id="event-new", host_id="host-X")
        new_case = self.store.insert_event(new_payload)["case_id"]

        relations = [
            RelationRecord(
                relation_id="rel-bad",
                relation_type=RelationType.SHARED_IDENTITY.value,
                source_id="event-new",
                target_id="case-old",
                confidence=0.7,
                evidence_paths=["event.identity.host_id"],
                explanation="shared host_id",
                created_at=_iso(0),
            ),
            RelationRecord(
                relation_id="rel-good",
                relation_type=RelationType.SAME_SESSION.value,
                source_id="event-new",
                target_id="case-old",
                confidence=0.7,
                evidence_paths=["event.session_id"],
                explanation="same session",
                created_at=_iso(0),
            ),
        ]
        decision = CaseAssignmentDecision(
            decision=ATTACH_DECISION,
            target_case_id="case-old",
            source_event_id="event-new",
            confidence=0.7,
            explanation="attach",
            evidence_paths=["event.identity.host_id", "event.session_id"],
            relation_records=relations,
        )

        # 让第一条 insert_relation 抛异常，第二条应仍成功。
        original_insert = self.store.insert_relation
        call_count = {"n": 0}

        def flaky_insert(record):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise RuntimeError("simulated first-relation write failure")
            return original_insert(record)

        self.store.insert_relation = flaky_insert
        try:
            summary = record_assignment_decision(
                self.store,
                case_id=new_case,
                event_id="event-new",
                decision=decision,
                retrieval_meta={"degraded": False},
            )
        finally:
            self.store.insert_relation = original_insert

        self.assertEqual(summary["relations_written"], 1)

        # timeline 仍写入，且记录了实际写入数。
        timeline = self.store.list_case_timeline(new_case, limit=50)
        decision_entries = [e for e in timeline if e["entry_type"] == "assignment_decision"]
        self.assertEqual(len(decision_entries), 1)
        self.assertEqual(decision_entries[0]["payload"]["relations_written"], 1)

    def test_append_timeline_failure_does_not_raise(self):
        """append_timeline_entry 失败不应抛异常（失败隔离，不阻塞 ingest）。"""
        mock_store = Mock()
        mock_store.insert_relation.return_value = None
        mock_store.append_timeline_entry.side_effect = RuntimeError("timeline write failed")

        decision = CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id="event-new",
            confidence=0.0,
            explanation="isolate",
            evidence_paths=[],
            relation_records=[],
        )
        # 不应抛异常。
        summary = record_assignment_decision(
            mock_store,
            case_id="case-x",
            event_id="event-new",
            decision=decision,
            retrieval_meta={"degraded": False},
        )
        self.assertEqual(summary["decision"], ISOLATE_DECISION)

    def test_replay_deterministic_for_same_decision(self):
        """同一 decision + meta 产出的 timeline payload 字段确定（可回放）。"""
        new_payload = _payload(event_id="event-new", host_id="host-X")
        new_case = self.store.insert_event(new_payload)["case_id"]

        decision, _recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_payload),
            exclude_event_id="event-new",
        )
        record_assignment_decision(
            self.store,
            case_id=new_case,
            event_id="event-new",
            decision=decision,
            retrieval_meta=meta,
        )

        timeline = self.store.list_case_timeline(new_case, limit=50)
        entry = next(e for e in timeline if e["entry_type"] == "assignment_decision")
        payload = entry["payload"]
        # 核心审计字段必须存在且类型确定。
        for key in (
            "event_id",
            "decision",
            "target_case_id",
            "confidence",
            "explanation",
            "degraded",
            "relations_written",
            "evidence_paths",
        ):
            self.assertIn(key, payload, f"missing audit key: {key}")
        self.assertIsInstance(payload["evidence_paths"], list)
        self.assertIsInstance(payload["confidence"], float)


# ---------------------------------------------------------------------------
# Task 4: top-K 召回边界测试
# ---------------------------------------------------------------------------


class TopKBoundaryTests(unittest.TestCase):
    """top-K 限制与非法值的回退。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ReportStore(str(Path(self.tmpdir.name) / "central.db"))
        self.store.initialize()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_top_k_one_returns_single_best_candidate(self):
        for i in range(3):
            self.store.insert_event(_payload(
                event_id=f"event-old-{i}",
                host_id="host-shared",
                minutes_ago=60 + i,
            ))
        new_event = _payload(event_id="event-new", host_id="host-shared")
        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=1,
            exclude_event_id="event-new",
        )
        self.assertEqual(len(result.evidence), 1)

    def test_top_k_zero_falls_back_to_default(self):
        self.store.insert_event(_payload(event_id="event-old", host_id="host-X", minutes_ago=60))
        new_event = _payload(event_id="event-new", host_id="host-X")
        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=0,
            exclude_event_id="event-new",
        )
        self.assertFalse(result.degraded)
        self.assertEqual(len(result.evidence), 1)

    def test_top_k_negative_falls_back_to_default(self):
        new_event = _payload(event_id="event-new", host_id="host-X")
        result = recall_candidates(
            self.store,
            _fingerprint(new_event),
            top_k=-5,
            exclude_event_id="event-new",
        )
        self.assertFalse(result.degraded)
        self.assertEqual(result.evidence, [])

    def test_recall_and_decide_respects_top_k(self):
        for i in range(5):
            self.store.insert_event(_payload(
                event_id=f"event-old-{i}",
                host_id="host-shared",
                minutes_ago=60 + i,
            ))
        new_event = _payload(event_id="event-new", host_id="host-shared")
        _decision, recalled, meta = recall_and_decide(
            self.store,
            _fingerprint(new_event),
            top_k=2,
            exclude_event_id="event-new",
        )
        self.assertLessEqual(len(recalled), 2)
        self.assertEqual(meta["top_k"], 2)


if __name__ == "__main__":
    unittest.main()
