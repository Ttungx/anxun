import sys
import unittest
from pathlib import Path
from typing import Any

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.report_mapper import build_edge_report_payload, build_event_package


class ReportMapperTests(unittest.TestCase):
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

    def test_build_edge_report_payload_matches_current_central_contract(self):
        result = {
            "meta": {
                "task_id": "task-123",
                "timestamp": "2026-04-08T09:30:00+00:00",
                "agent_version": "1.0.0",
                "processing_time_ms": 812,
            },
            "statistics": {
                "total_packets": 128,
                "total_flows": 12,
                "normal_flows_dropped": 10,
                "anomaly_flows_detected": 2,
                "svm_filter_rate": "83.33%",
                "bandwidth_reduction": "81.4%",
            },
            "threats": [
                {
                    "id": "threat-001",
                    "five_tuple": {
                        "src_ip": "10.0.0.5",
                        "dst_ip": "8.8.8.8",
                        "src_port": 50123,
                        "dst_port": 443,
                        "protocol": "TCP",
                    },
                    "classification": {
                        "primary_label": "Botnet",
                        "secondary_label": "C2 Beaconing",
                        "confidence": "0.91",
                        "model": "Qwen3.5-0.8B",
                    },
                    "flow_metadata": {
                        "packet_count": 8,
                        "byte_count": 4120,
                    },
                    "token_info": {
                        "token_count": 128,
                        "truncated": True,
                    },
                }
            ],
            "metrics": {
                "original_pcap_size_bytes": 4096,
                "json_output_size_bytes": 762,
                "bandwidth_saved_percent": 81.4,
            },
        }

        payload = build_edge_report_payload(
            result=result,
            edge_id="edge1",
            max_time_window=60,
            max_packet_count=10,
            max_token_length=690,
        )

        self.assertEqual(payload["edge_id"], "edge1")
        self.assertEqual(payload["report_id"], "task-123")
        self.assertEqual(payload["source"], "edge-agent")
        self.assertEqual(payload["intel"]["schema_version"], "edge-intel/v1")
        self.assertEqual(payload["intel"]["summary"]["threat_count"], 2)
        self.assertEqual(payload["intel"]["summary"]["risk_level"], "medium")
        self.assertEqual(payload["intel"]["metrics"]["bandwidth_saved_percent"], 81.4)
        self.assertEqual(payload["intel"]["threats"][0]["threat_id"], "threat-001")
        self.assertEqual(payload["intel"]["threats"][0]["confidence"], 0.91)
        self.assertEqual(
            payload["intel"]["threats"][0]["evidence"]["edge_classification"]["primary_label"],
            "Botnet",
        )
        self.assertEqual(
            payload["intel"]["context"]["analysis_constraints"],
            {
                "max_time_window_s": 60,
                "max_packet_count": 10,
                "max_token_length": 690,
            },
        )
        # When no incidents are present, incidents list should be empty
        self.assertEqual(payload["intel"]["incidents"], [])
        self._assert_no_forbidden_fields(payload)

    def test_build_event_package_includes_identity_evidence_and_retrieval_handle(self):
        result = {
            "meta": {"timestamp": "2026-04-12T09:00:00Z", "agent_version": "edge-agent-v1"},
            "threats": [
                {
                    "classification": {
                        "primary_label": "Botnet",
                        "secondary_label": "C2 Beaconing",
                        "confidence": 0.88,
                    },
                    "flow_metadata": {"packet_count": 6, "byte_count": 2048},
                    "token_info": {"top_tokens": ["dns", "txt"], "protocol_anomalies": ["beaconing"]},
                    "five_tuple": {
                        "src_ip": "10.0.0.5",
                        "dst_ip": "8.8.8.8",
                        "src_port": 50000,
                        "dst_port": 443,
                        "protocol": "TCP",
                    },
                }
            ],
        }

        package = build_event_package(
            result=result,
            edge_id="edge1",
            event_id="event-001",
            flow_id="flow-001",
            session_id="session-001",
            evidence_id="evidence-001",
            available_levels=["summary_plus", "evidence_plus"],
        )

        self.assertEqual(package["event_id"], "event-001")
        self.assertEqual(package["event"]["identity"]["flow_id"], "flow-001")
        self.assertEqual(package["event"]["edge_assessment"]["edge_label"], "Botnet")
        self.assertEqual(package["event"]["retrieval_handle"]["evidence_id"], "evidence-001")
        self.assertIn("summary_plus", package["event"]["retrieval_handle"]["available_levels"])
        self._assert_no_forbidden_fields(package)

    def test_build_event_package_filters_retrieval_levels_to_structured_allowlist(self):
        package = build_event_package(
            result={"meta": {"timestamp": "2026-04-12T09:00:00Z"}, "threats": []},
            edge_id="edge1",
            event_id="event-allowlist",
            flow_id="flow-allowlist",
            session_id="session-allowlist",
            evidence_id="evidence-allowlist",
            available_levels=[
                "raw_window",
                "summary_plus",
                "unknown",
                "evidence_plus",
                "summary_plus",
                "correlated_flows",
            ],
        )

        self.assertEqual(
            package["event"]["retrieval_handle"]["available_levels"],
            ["summary_plus", "evidence_plus", "correlated_flows"],
        )
        self.assertNotIn("max_raw_window_seconds", package["event"]["retrieval_handle"])

    def test_build_edge_report_payload_parses_float_like_anomaly_count_string(self):
        result = {
            "meta": {"task_id": "task-124", "timestamp": "2026-04-12T10:00:00Z"},
            "statistics": {"anomaly_flows_detected": "2.0"},
            "threats": [],
            "metrics": {},
        }

        payload = build_edge_report_payload(
            result=result,
            edge_id="edge1",
            max_time_window=60,
            max_packet_count=10,
            max_token_length=690,
        )

        self.assertEqual(payload["intel"]["summary"]["threat_count"], 2)
        self.assertEqual(payload["intel"]["summary"]["risk_level"], "medium")

    def test_build_event_package_normalizes_missing_edge_and_llm_labels(self):
        result = {
            "meta": {"timestamp": "2026-04-12T09:00:00Z"},
            "threats": [
                {
                    "classification": {
                        "primary_label": None,
                        "secondary_label": " ",
                    }
                }
            ],
        }

        package = build_event_package(
            result=result,
            edge_id="edge1",
            event_id="event-002",
            flow_id="flow-002",
            session_id="session-002",
            evidence_id="evidence-002",
            available_levels=["summary_plus"],
        )

        self.assertEqual(package["event"]["edge_assessment"]["edge_label"], "Unknown")
        self.assertEqual(package["event"]["edge_assessment"]["llm_label"], "Unknown")

    def test_build_edge_report_payload_degrades_safely_for_non_mapping_threat_entries(self):
        result = {
            "meta": {"task_id": "task-125", "timestamp": "2026-04-12T10:05:00Z"},
            "statistics": {"anomaly_flows_detected": 2},
            "threats": ["bad-threat", None],
            "metrics": {},
        }

        payload = build_edge_report_payload(
            result=result,
            edge_id="edge1",
            max_time_window=60,
            max_packet_count=10,
            max_token_length=690,
        )

        self.assertEqual(len(payload["intel"]["threats"]), 2)
        self.assertIsNone(payload["intel"]["threats"][0]["threat_id"])
        self.assertEqual(payload["intel"]["threats"][0]["title"], "Unknown")
        self.assertEqual(payload["intel"]["threats"][0]["category"], "Unknown")
        self.assertEqual(payload["intel"]["threats"][0]["summary"], "Edge-detected suspicious flow")
        self._assert_no_forbidden_fields(payload)

    def test_build_event_package_degrades_safely_for_non_mapping_first_threat(self):
        result = {
            "meta": {"timestamp": "2026-04-12T09:05:00Z"},
            "threats": ["bad-threat"],
        }

        package = build_event_package(
            result=result,
            edge_id="edge1",
            event_id="event-003",
            flow_id="flow-003",
            session_id="session-003",
            evidence_id="evidence-003",
            available_levels=["summary_plus"],
        )

        self.assertEqual(package["event"]["edge_assessment"]["edge_label"], "Unknown")
        self.assertEqual(package["event"]["edge_assessment"]["llm_label"], "Unknown")
        self.assertEqual(package["event"]["lightweight_evidence"]["key_tokens"], [])
        self.assertEqual(package["event"]["flow_summary"]["packet_count"], None)
        self._assert_no_forbidden_fields(package)

    def test_build_edge_report_payload_includes_incidents(self):
        """Report payload should include incident summaries when present."""
        result = {
            "meta": {
                "task_id": "task-inc-001",
                "timestamp": "2026-04-17T10:00:00Z",
                "agent_version": "1.0.0",
            },
            "statistics": {
                "total_packets": 100,
                "total_flows": 5,
                "normal_flows_dropped": 2,
                "anomaly_flows_detected": 3,
            },
            "threats": [
                {
                    "id": "threat-001",
                    "five_tuple": {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.10", "dst_port": 445, "protocol": "TCP"},
                    "classification": {"primary_label": "Suspicious", "final_label": "Suspicious", "evidence_signals": ["dst_port_445"]},
                    "flow_metadata": {"packet_count": 8, "byte_count": 3200},
                    "token_info": {"token_count": 50, "truncated": False},
                },
                {
                    "id": "threat-002",
                    "five_tuple": {"src_ip": "10.0.0.6", "dst_ip": "10.0.0.10", "dst_port": 445, "protocol": "TCP"},
                    "classification": {"primary_label": "Suspicious", "final_label": "Suspicious", "evidence_signals": ["dst_port_445"]},
                    "flow_metadata": {"packet_count": 6, "byte_count": 2400},
                    "token_info": {"token_count": 40, "truncated": False},
                },
                {
                    "id": "threat-003",
                    "five_tuple": {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.20", "dst_port": 80, "protocol": "TCP"},
                    "classification": {"primary_label": "Scan", "final_label": "Scan", "evidence_signals": ["port_scan"]},
                    "flow_metadata": {"packet_count": 3, "byte_count": 1200},
                    "token_info": {"token_count": 30, "truncated": False},
                },
            ],
            "incidents": [
                {
                    "incident_id": "incident-smb-abc12345",
                    "headline": "Suspicious activity toward 10.0.0.10:445",
                    "final_label": "Suspicious",
                    "risk_level": "medium",
                    "supporting_threat_count": 2,
                    "supporting_threat_ids": ["threat-001", "threat-002"],
                    "top_evidence_signals": ["dst_port_445"],
                    "primary_five_tuples": [
                        {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.10", "dst_port": 445, "protocol": "TCP"},
                    ],
                    "rationale": "2 related anomalous flows were grouped into one incident.",
                },
                {
                    "incident_id": "incident-scan-def67890",
                    "headline": "Scan activity toward 10.0.0.20:80",
                    "final_label": "Scan",
                    "risk_level": "medium",
                    "supporting_threat_count": 1,
                    "supporting_threat_ids": ["threat-003"],
                    "top_evidence_signals": ["port_scan"],
                    "primary_five_tuples": [
                        {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.20", "dst_port": 80, "protocol": "TCP"},
                    ],
                    "rationale": "1 related anomalous flows were grouped into one incident.",
                },
            ],
            "metrics": {
                "original_pcap_size_bytes": 2048,
                "json_output_size_bytes": 800,
                "bandwidth_saved_percent": 60.0,
            },
        }

        payload = build_edge_report_payload(
            result=result,
            edge_id="edge1",
            max_time_window=60,
            max_packet_count=10,
            max_token_length=690,
        )

        self.assertEqual(len(payload["intel"]["incidents"]), 2)
        self.assertEqual(payload["intel"]["incidents"][0]["final_label"], "Suspicious")
        self.assertEqual(payload["intel"]["incidents"][0]["supporting_threat_count"], 2)
        self.assertEqual(payload["intel"]["incidents"][0]["supporting_threat_ids"], ["threat-001", "threat-002"])
        self.assertEqual(payload["intel"]["incidents"][1]["final_label"], "Scan")
        # Headline should come from top incident
        self.assertEqual(payload["intel"]["summary"]["headline"], "Suspicious activity toward 10.0.0.10:445")
        self._assert_no_forbidden_fields(payload)

    def test_build_edge_report_payload_handles_empty_incidents(self):
        """When incidents key is missing, payload should have empty list."""
        result = {
            "meta": {"task_id": "task-no-inc", "timestamp": "2026-04-17T10:00:00Z"},
            "statistics": {"anomaly_flows_detected": 0},
            "threats": [],
            "metrics": {},
        }

        payload = build_edge_report_payload(
            result=result,
            edge_id="edge1",
            max_time_window=60,
            max_packet_count=10,
            max_token_length=690,
        )

        self.assertEqual(payload["intel"]["incidents"], [])
        self._assert_no_forbidden_fields(payload)
