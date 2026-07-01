import sys
import unittest
from pathlib import Path
from typing import Any

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.report_mapper import build_event_package


class ReportMapperLocalContextTests(unittest.TestCase):
    FORBIDDEN_FIELDS = {
        "pcap",
        "pcapbase64",
        "pcapbytes",
        "pcapfile",
        "rawpcap",
        "payload",
        "payloadbase64",
        "payloadbytes",
        "payloadhex",
        "rawpayload",
        "rawpayloadhex",
        "rawpacket",
        "rawpackets",
        "rawbytes",
        "flowtext",
        "packetbytes",
        "packethex",
        "applicationpayload",
        "fulll7content",
        "behaviorfeatures",
    }

    def _assert_no_forbidden_fields(self, obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                normalized = "".join(ch.lower() for ch in key if ch.isalnum())
                if normalized in self.FORBIDDEN_FIELDS:
                    self.fail(f"Forbidden field detected: {key}")
                self._assert_no_forbidden_fields(value)
        elif isinstance(obj, list):
            for item in obj:
                self._assert_no_forbidden_fields(item)

    def _build_package(self, result: dict[str, Any]) -> dict[str, Any]:
        return build_event_package(
            result=result,
            edge_id="edge1",
            event_id="event-001",
            flow_id="flow-001",
            session_id="session-001",
            evidence_id="evidence-001",
            available_levels=["summary_plus"],
        )

    def test_primary_incident_behavior_features_populate_local_context(self):
        package = self._build_package(
            {
                "meta": {"timestamp": "2026-04-12T09:00:00Z"},
                "threats": [
                    {
                        "classification": {
                            "primary_label": "Suspicious",
                            "confidence": 0.81,
                        }
                    }
                ],
                "incidents": [
                    {
                        "supporting_threat_count": "3.0",
                        "final_label": "C2 Beaconing",
                        "refined_confidence": 0.94,
                        "classification_reason": "Periodic DNS-like beaconing from one source.",
                        "behavior_features": {
                            "source_burst_score": 0.72,
                            "unique_source_port_count": 5,
                            "interval_distribution": {
                                "is_periodic": True,
                                "median_seconds": 30.5,
                            },
                            "raw_payload": "must not be copied",
                        },
                    }
                ],
            }
        )

        local_context = package["event"]["local_context"]
        self.assertEqual(local_context["similar_event_count"], 3)
        self.assertEqual(local_context["source_burst_score"], 0.72)
        self.assertEqual(local_context["unique_source_port_count"], 5)
        self.assertIs(local_context["is_behaviorally_periodic"], True)
        self.assertEqual(local_context["interval_median_seconds"], 30.5)
        self.assertEqual(local_context["refined_label"], "C2 Beaconing")
        self.assertEqual(local_context["refined_confidence"], 0.94)
        self.assertEqual(
            local_context["classification_reason"],
            "Periodic DNS-like beaconing from one source.",
        )
        self.assertIsNone(local_context["destination_burst_score"])
        self.assertIs(local_context["is_first_seen"], True)
        self.assertEqual(local_context["impacted_host_count"], 1)
        self.assertEqual(local_context["recent_neighbor_events"], [])
        self._assert_no_forbidden_fields(local_context)

    def test_local_context_prefers_incident_matching_packaged_flow_id(self):
        package = self._build_package(
            {
                "threats": [
                    {
                        "classification": {
                            "primary_label": "Suspicious",
                            "confidence": 0.81,
                        }
                    }
                ],
                "incidents": [
                    {
                        "supporting_threat_count": 9,
                        "supporting_threat_ids": ["flow-999"],
                        "final_label": "Scan",
                        "refined_confidence": 0.72,
                        "classification_reason": "First incident should not be primary.",
                        "behavior_features": {
                            "source_burst_score": 0.11,
                            "unique_source_port_count": 2,
                            "interval_distribution": {
                                "is_periodic": False,
                                "median_seconds": 4.0,
                            },
                        },
                    },
                    {
                        "supporting_threat_count": 3,
                        "supporting_threat_ids": ["flow-001", "flow-002"],
                        "final_label": "C2",
                        "refined_confidence": 0.86,
                        "classification_reason": "Matched packaged flow.",
                        "behavior_features": {
                            "source_burst_score": 0.87,
                            "unique_source_port_count": 1,
                            "interval_distribution": {
                                "is_periodic": True,
                                "median_seconds": 16.5,
                            },
                        },
                    },
                ],
            }
        )

        local_context = package["event"]["local_context"]
        self.assertEqual(local_context["similar_event_count"], 3)
        self.assertEqual(local_context["source_burst_score"], 0.87)
        self.assertEqual(local_context["unique_source_port_count"], 1)
        self.assertIs(local_context["is_behaviorally_periodic"], True)
        self.assertEqual(local_context["interval_median_seconds"], 16.5)
        self.assertEqual(local_context["refined_label"], "C2")
        self.assertEqual(local_context["refined_confidence"], 0.86)
        self.assertEqual(local_context["classification_reason"], "Matched packaged flow.")

    def test_missing_incidents_preserves_defaults_and_refined_label_falls_back_to_edge_label(self):
        package = self._build_package(
            {
                "threats": [
                    {
                        "classification": {
                            "primary_label": "Botnet",
                            "confidence": 0.82,
                        }
                    }
                ]
            }
        )

        self.assertEqual(
            package["event"]["local_context"],
            {
                "similar_event_count": 1,
                "source_burst_score": None,
                "unique_source_port_count": None,
                "is_behaviorally_periodic": None,
                "interval_median_seconds": None,
                "refined_label": "Botnet",
                "refined_confidence": None,
                "classification_reason": None,
                "destination_burst_score": None,
                "is_first_seen": True,
                "impacted_host_count": 1,
                "recent_neighbor_events": [],
            },
        )

    def test_malformed_incident_behavior_fields_fall_back_safely(self):
        package = self._build_package(
            {
                "threats": [
                    {
                        "classification": {
                            "primary_label": "Scan",
                        }
                    }
                ],
                "incidents": [
                    {
                        "supporting_threat_count": -4,
                        "final_label": "",
                        "behavior_features": "not-a-mapping",
                    }
                ],
            }
        )

        local_context = package["event"]["local_context"]
        self.assertEqual(local_context["similar_event_count"], 0)
        self.assertIsNone(local_context["source_burst_score"])
        self.assertIsNone(local_context["unique_source_port_count"])
        self.assertIsNone(local_context["is_behaviorally_periodic"])
        self.assertIsNone(local_context["interval_median_seconds"])
        self.assertEqual(local_context["refined_label"], "Scan")
        self.assertIsNone(local_context["refined_confidence"])
        self.assertIsNone(local_context["classification_reason"])

        package = self._build_package(
            {
                "threats": [{"classification": {"primary_label": "Botnet"}}],
                "incidents": ["not-a-mapping"],
            }
        )
        self.assertEqual(package["event"]["local_context"]["similar_event_count"], 1)
        self.assertEqual(package["event"]["local_context"]["refined_label"], "Botnet")

    def test_local_context_does_not_include_forbidden_raw_fields(self):
        package = self._build_package(
            {
                "threats": [{"classification": {"primary_label": "Suspicious"}}],
                "incidents": [
                    {
                        "supporting_threat_count": 2,
                        "final_label": "Suspicious",
                        "payload": "must not be copied",
                        "pcap": "must not be copied",
                        "behavior_features": {
                            "source_burst_score": 0.2,
                            "raw_packet": "must not be copied",
                            "interval_distribution": {"median_seconds": 10},
                        },
                    }
                ],
            }
        )

        self._assert_no_forbidden_fields(package["event"]["local_context"])

    def test_nested_malformed_allowlisted_values_fall_back_without_leaking_raw_fields(self):
        package = self._build_package(
            {
                "threats": [{"classification": {"primary_label": "Botnet"}}],
                "incidents": [
                    {
                        "final_label": "",
                        "refined_confidence": {"payload": "must not be copied"},
                        "classification_reason": {"raw_packet": "must not be copied"},
                        "behavior_features": {
                            "source_burst_score": {"raw_packet": "must not be copied"},
                            "unique_source_port_count": {"payload": "must not be copied"},
                            "interval_distribution": {
                                "is_periodic": {"raw_payload": "must not be copied"},
                                "median_seconds": [{"pcap": "must not be copied"}],
                            },
                        },
                    }
                ],
            }
        )

        local_context = package["event"]["local_context"]
        self.assertIsNone(local_context["source_burst_score"])
        self.assertIsNone(local_context["unique_source_port_count"])
        self.assertIsNone(local_context["is_behaviorally_periodic"])
        self.assertIsNone(local_context["interval_median_seconds"])
        self.assertEqual(local_context["refined_label"], "Botnet")
        self.assertIsNone(local_context["refined_confidence"])
        self.assertIsNone(local_context["classification_reason"])
        self._assert_no_forbidden_fields(local_context)


if __name__ == "__main__":
    unittest.main()
