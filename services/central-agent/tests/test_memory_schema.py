from __future__ import annotations

import json
import unittest
from uuid import uuid4

from app.memory_schema import (
    ATTACH_DECISION,
    ISOLATE_DECISION,
    LINK_DECISION,
    MERGE_DECISION,
    CaseAssignmentDecision,
    CaseViewBundle,
    DecisionType,
    MemoryFingerprint,
    RecalledEvidence,
    RelationRecord,
    RelationType,
    extract_memory_fingerprint,
)


def _sample_event_payload(
    *,
    session_id: str = "session-1",
    host_id: str | None = "host-abc",
    asset_id: str | None = "asset-xyz",
    user_id: str | None = None,
    src_ip: str | None = "10.0.0.1",
    dst_ip: str | None = "1.1.1.1",
    domain: str | None = "evil.example.com",
    iocs: list[str] | None = None,
    edge_label: str = "C2 Beacon",
) -> dict:
    identity: dict = {"host_id": host_id, "asset_id": asset_id, "user_id": user_id}
    identity = {k: v for k, v in identity.items() if v is not None}
    flow_summary: dict = {"src_ip": src_ip, "dst_ip": dst_ip, "domain": domain}
    flow_summary = {k: v for k, v in flow_summary.items() if v is not None}
    evidence: dict = {"iocs": iocs or ["bad-hash-1", "evil-domain-2"]}
    return {
        "identity": identity,
        "flow_summary": flow_summary,
        "edge_assessment": {"edge_label": edge_label, "edge_confidence": 0.8},
        "lightweight_evidence": evidence,
    }


class RelationTypeTests(unittest.TestCase):
    def test_all_seven_relation_types_present(self):
        expected = {
            "same_session",
            "shared_identity",
            "shared_ioc",
            "same_dst_ip",
            "same_domain",
            "similar_behavior_signature",
            "cross_edge_campaign",
        }
        actual = {rt.value for rt in RelationType}
        self.assertEqual(actual, expected)

    def test_relation_type_values_are_stable_strings(self):
        for rt in RelationType:
            self.assertIsInstance(rt.value, str)
            self.assertTrue(rt.value)


class RelationRecordTests(unittest.TestCase):
    def _record(self, **overrides) -> RelationRecord:
        defaults = dict(
            relation_id=str(uuid4()),
            relation_type=RelationType.SHARED_IDENTITY.value,
            source_id="case-a",
            target_id="case-b",
            confidence=0.72,
            evidence_paths=["event.identity.host_id"],
            explanation="shared host_id host-abc",
            created_at="2026-06-30T00:00:00+00:00",
        )
        defaults.update(overrides)
        return RelationRecord(**defaults)

    def test_construction_preserves_all_fields(self):
        record = self._record()
        self.assertEqual(record.relation_type, "shared_identity")
        self.assertEqual(record.source_id, "case-a")
        self.assertEqual(record.target_id, "case-b")
        self.assertEqual(record.confidence, 0.72)
        self.assertEqual(record.evidence_paths, ["event.identity.host_id"])
        self.assertEqual(record.explanation, "shared host_id host-abc")

    def test_to_dict_is_json_serializable(self):
        record = self._record()
        serialized = json.dumps(record.to_dict())
        self.assertIsInstance(serialized, str)
        restored = json.loads(serialized)
        self.assertEqual(restored["relation_type"], "shared_identity")
        self.assertEqual(restored["confidence"], 0.72)

    def test_from_dict_round_trip(self):
        record = self._record()
        restored = RelationRecord.from_dict(record.to_dict())
        self.assertEqual(restored, record)

    def test_confidence_clamped_to_unit_interval(self):
        record = self._record(confidence=1.5)
        self.assertEqual(record.confidence, 1.0)
        record = self._record(confidence=-0.3)
        self.assertEqual(record.confidence, 0.0)

    def test_invalid_relation_type_rejected(self):
        with self.assertRaises(ValueError):
            self._record(relation_type="not_a_real_relation")


class MemoryFingerprintTests(unittest.TestCase):
    def test_extract_fingerprint_captures_all_strong_rule_keys(self):
        payload = _sample_event_payload()
        fp = extract_memory_fingerprint(
            event_id="event-1",
            edge_id="edge-a",
            flow_id="flow-1",
            session_id="session-1",
            event_payload=payload,
        )
        self.assertIsInstance(fp, MemoryFingerprint)
        self.assertEqual(fp.event_id, "event-1")
        self.assertEqual(fp.edge_id, "edge-a")
        self.assertEqual(fp.session_id, "session-1")
        self.assertEqual(fp.host_ids, ["host-abc"])
        self.assertEqual(fp.asset_ids, ["asset-xyz"])
        self.assertEqual(fp.user_ids, [])
        self.assertEqual(fp.src_ips, ["10.0.0.1"])
        self.assertEqual(fp.dst_ips, ["1.1.1.1"])
        self.assertEqual(fp.domains, ["evil.example.com"])
        self.assertEqual(fp.iocs, ["bad-hash-1", "evil-domain-2"])

    def test_recall_keys_are_deterministic_and_auditable(self):
        payload = _sample_event_payload()
        fp = extract_memory_fingerprint(
            event_id="event-1",
            edge_id="edge-a",
            flow_id="flow-1",
            session_id="session-1",
            event_payload=payload,
        )
        keys = fp.recall_keys()
        # Each key is (key_type, key_value) tuple — auditable and deterministic.
        self.assertTrue(all(isinstance(k, tuple) and len(k) == 2 for k in keys))
        key_types = {k[0] for k in keys}
        self.assertIn("session_id", key_types)
        self.assertIn("host_id", key_types)
        self.assertIn("asset_id", key_types)
        self.assertIn("src_ip", key_types)
        self.assertIn("dst_ip", key_types)
        self.assertIn("domain", key_types)
        self.assertIn("ioc", key_types)
        # Same input -> same output (replayability).
        self.assertEqual(keys, fp.recall_keys())

    def test_extract_fingerprint_handles_missing_blocks_gracefully(self):
        # No identity, no flow_summary, no evidence — must not raise.
        fp = extract_memory_fingerprint(
            event_id="event-2",
            edge_id="edge-b",
            flow_id="flow-2",
            session_id="session-2",
            event_payload={},
        )
        self.assertEqual(fp.host_ids, [])
        self.assertEqual(fp.dst_ips, [])
        self.assertEqual(fp.iocs, [])
        # session_id is always present (required field at event package level).
        self.assertEqual(fp.recall_keys(), [("session_id", "session-2")])

    def test_extract_fingerprint_ignores_blank_and_non_string_values(self):
        payload = {
            "identity": {"host_id": "  ", "asset_id": None, "user_id": "user-1"},
            "flow_summary": {"dst_ip": "", "domain": "real.example.com"},
            "lightweight_evidence": {"iocs": ["", "  ", "real-ioc"]},
        }
        fp = extract_memory_fingerprint(
            event_id="event-3",
            edge_id="edge-c",
            flow_id="flow-3",
            session_id="session-3",
            event_payload=payload,
        )
        self.assertEqual(fp.host_ids, [])
        self.assertEqual(fp.asset_ids, [])
        self.assertEqual(fp.user_ids, ["user-1"])
        self.assertEqual(fp.dst_ips, [])
        self.assertEqual(fp.domains, ["real.example.com"])
        self.assertEqual(fp.iocs, ["real-ioc"])


class RecalledEvidenceTests(unittest.TestCase):
    def _evidence(self, **overrides) -> RecalledEvidence:
        defaults = dict(
            case_id="case-old",
            event_id="event-old",
            edge_id="edge-a",
            reported_at="2026-06-29T00:00:00+00:00",
            recall_reason="shared_ioc:host_id:host-abc",
            recall_priority=1,
            signal_summary={"edge_label": "C2 Beacon", "host_id": "host-abc"},
            confidence=0.8,
        )
        defaults.update(overrides)
        return RecalledEvidence(**defaults)

    def test_construction_and_to_dict_round_trip(self):
        ev = self._evidence()
        rendered = ev.to_dict()
        self.assertEqual(rendered["recall_reason"], "shared_ioc:host_id:host-abc")
        self.assertEqual(rendered["recall_priority"], 1)
        restored = RecalledEvidence.from_dict(rendered)
        self.assertEqual(restored, ev)

    def test_signal_summary_must_be_dict(self):
        with self.assertRaises(ValueError):
            self._evidence(signal_summary=["not", "a", "dict"])

    def test_confidence_clamped(self):
        self.assertEqual(self._evidence(confidence=2.0).confidence, 1.0)
        self.assertEqual(self._evidence(confidence=-1.0).confidence, 0.0)


class CaseAssignmentDecisionTests(unittest.TestCase):
    def test_attach_decision_carries_target_and_relation(self):
        relation = RelationRecord(
            relation_id="r1",
            relation_type=RelationType.SHARED_IDENTITY.value,
            source_id="event-new",
            target_id="case-existing",
            confidence=0.8,
            evidence_paths=["event.identity.host_id"],
            explanation="shared host_id",
            created_at="2026-06-30T00:00:00+00:00",
        )
        decision = CaseAssignmentDecision(
            decision=ATTACH_DECISION,
            target_case_id="case-existing",
            source_event_id="event-new",
            confidence=0.8,
            explanation="host_id matches existing case",
            evidence_paths=["event.identity.host_id"],
            relation_records=[relation],
        )
        self.assertEqual(decision.decision, "attach")
        self.assertEqual(decision.target_case_id, "case-existing")
        self.assertEqual(len(decision.relation_records), 1)

    def test_link_decision_does_not_imply_attach(self):
        decision = CaseAssignmentDecision(
            decision=LINK_DECISION,
            target_case_id="case-related",
            source_event_id="event-new",
            confidence=0.5,
            explanation="shared dst_ip but different host",
            evidence_paths=["event.flow_summary.dst_ip"],
            relation_records=[],
        )
        self.assertEqual(decision.decision, "link")
        # link keeps the new event in its own case but records a soft relation.
        self.assertEqual(decision.target_case_id, "case-related")

    def test_merge_decision_requires_high_confidence(self):
        decision = CaseAssignmentDecision(
            decision=MERGE_DECISION,
            target_case_id="case-existing",
            source_event_id="event-new",
            confidence=0.92,
            explanation="same session, same host, same IOC",
            evidence_paths=[
                "event.identity.host_id",
                "event.identity.session_id",
                "event.lightweight_evidence.iocs",
            ],
            relation_records=[],
        )
        self.assertEqual(decision.decision, "merge")
        self.assertGreaterEqual(decision.confidence, 0.85)

    def test_isolate_decision_has_no_target(self):
        decision = CaseAssignmentDecision(
            decision=ISOLATE_DECISION,
            target_case_id=None,
            source_event_id="event-new",
            confidence=0.0,
            explanation="no historical match",
            evidence_paths=[],
            relation_records=[],
        )
        self.assertEqual(decision.decision, "isolate")
        self.assertIsNone(decision.target_case_id)

    def test_to_dict_round_trip_preserves_relations(self):
        relation = RelationRecord(
            relation_id="r1",
            relation_type=RelationType.SAME_DST_IP.value,
            source_id="event-new",
            target_id="case-existing",
            confidence=0.6,
            evidence_paths=["event.flow_summary.dst_ip"],
            explanation="shared dst_ip 1.1.1.1",
            created_at="2026-06-30T00:00:00+00:00",
        )
        decision = CaseAssignmentDecision(
            decision=ATTACH_DECISION,
            target_case_id="case-existing",
            source_event_id="event-new",
            confidence=0.6,
            explanation="shared dst_ip",
            evidence_paths=["event.flow_summary.dst_ip"],
            relation_records=[relation],
        )
        rendered = decision.to_dict()
        self.assertEqual(len(rendered["relation_records"]), 1)
        restored = CaseAssignmentDecision.from_dict(rendered)
        self.assertEqual(restored, decision)

    def test_invalid_decision_type_rejected(self):
        with self.assertRaises(ValueError):
            CaseAssignmentDecision(
                decision="bogus",
                target_case_id="case-x",
                source_event_id="event-x",
                confidence=0.5,
                explanation="x",
                evidence_paths=[],
                relation_records=[],
            )


class CaseViewBundleTests(unittest.TestCase):
    def _bundle(self, **overrides) -> CaseViewBundle:
        defaults = dict(
            case_id="case-1",
            case_header={"case_id": "case-1", "status": "new", "primary_event_id": "event-1"},
            current_event={"event_id": "event-1", "edge_id": "edge-a"},
            correlation_summary={"case_id": "case-1", "event_count": 1, "edge_count": 1},
            recent_timeline=[{"timeline_id": "t1", "entry_type": "event_ingested"}],
            recalled_evidence=[
                RecalledEvidence(
                    case_id="case-old",
                    event_id="event-old",
                    edge_id="edge-a",
                    reported_at="2026-06-29T00:00:00+00:00",
                    recall_reason="shared_ioc:host_id:host-abc",
                    recall_priority=1,
                    signal_summary={"edge_label": "C2 Beacon"},
                    confidence=0.8,
                )
            ],
            related_cases=[{"case_id": "case-old", "status": "resolved", "final_label": "C2 Beacon"}],
            retrieval_meta={"degraded": False, "top_k": 5, "priorities_used": [1, 2, 3]},
        )
        defaults.update(overrides)
        return CaseViewBundle(**defaults)

    def test_minimum_fields_present(self):
        bundle = self._bundle()
        self.assertEqual(bundle.case_id, "case-1")
        self.assertEqual(bundle.bundle_version, "case-view/v1")
        self.assertIsInstance(bundle.case_header, dict)
        self.assertIsInstance(bundle.current_event, dict)
        self.assertIsInstance(bundle.correlation_summary, dict)
        self.assertIsInstance(bundle.recent_timeline, list)
        self.assertIsInstance(bundle.recalled_evidence, list)
        self.assertIsInstance(bundle.related_cases, list)
        self.assertIsInstance(bundle.retrieval_meta, dict)

    def test_to_dict_is_json_serializable(self):
        bundle = self._bundle()
        rendered = bundle.to_dict()
        # Must be JSON-serializable for LLM input / audit log.
        serialized = json.dumps(rendered)
        self.assertIsInstance(serialized, str)
        restored = json.loads(serialized)
        self.assertEqual(restored["case_id"], "case-1")
        self.assertEqual(restored["bundle_version"], "case-view/v1")
        self.assertEqual(len(restored["recalled_evidence"]), 1)
        self.assertEqual(
            restored["recalled_evidence"][0]["recall_reason"],
            "shared_ioc:host_id:host-abc",
        )

    def test_to_dict_preserves_recalled_evidence_as_dict_list(self):
        bundle = self._bundle()
        rendered = bundle.to_dict()
        self.assertTrue(all(isinstance(item, dict) for item in rendered["recalled_evidence"]))

    def test_retrieval_meta_includes_degraded_flag(self):
        bundle = self._bundle(retrieval_meta={"degraded": True, "reason": "retrieval_exception"})
        self.assertTrue(bundle.retrieval_meta["degraded"])
        self.assertEqual(bundle.retrieval_meta["reason"], "retrieval_exception")

    def test_empty_bundle_is_valid(self):
        # Degraded path: no recalled evidence, no related cases.
        bundle = self._bundle(
            recalled_evidence=[],
            related_cases=[],
            retrieval_meta={"degraded": True, "reason": "no_candidates"},
        )
        rendered = bundle.to_dict()
        self.assertEqual(rendered["recalled_evidence"], [])
        self.assertEqual(rendered["related_cases"], [])


class DecisionTypeConstantsTests(unittest.TestCase):
    def test_decision_constants_match_enum(self):
        self.assertEqual(ATTACH_DECISION, DecisionType.ATTACH.value)
        self.assertEqual(LINK_DECISION, DecisionType.LINK.value)
        self.assertEqual(MERGE_DECISION, DecisionType.MERGE.value)
        self.assertEqual(ISOLATE_DECISION, DecisionType.ISOLATE.value)


if __name__ == "__main__":
    unittest.main()
