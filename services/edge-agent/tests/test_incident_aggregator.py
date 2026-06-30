import sys
from pathlib import Path
from datetime import datetime, timedelta

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

import unittest
from app.incident_aggregator import aggregate_incidents


class AggregateIncidentsTests(unittest.TestCase):

    def _suspicious_flow(
        self,
        index,
        *,
        dst_ip="10.0.0.10",
        dst_port=443,
        src_port=None,
        start_time=None,
        packet_count=2,
        byte_count=400,
    ):
        return {
            "id": f"threat-{index:03d}",
            "five_tuple": {
                "src_ip": f"10.0.1.{index % 250 + 1}",
                "src_port": src_port if src_port is not None else 50000 + index,
                "dst_ip": dst_ip,
                "dst_port": dst_port,
                "protocol": "TCP",
            },
            "flow_metadata": {
                "start_time": start_time,
                "packet_count": packet_count,
                "byte_count": byte_count,
            },
            "classification": {
                "final_label": "Suspicious",
                "evidence_signals": ["anomaly_score"],
            },
        }

    def test_periodic_suspicious_bucket_upgrades_to_c2_incident(self):
        base_time = datetime(2026, 1, 1, 0, 0, 0)
        threats = [
            self._suspicious_flow(
                i,
                src_port=4444,
                start_time=(base_time + timedelta(seconds=i * 16.5)).isoformat(),
            )
            for i in range(48)
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        incident = incidents[0]
        self.assertEqual(incident["base_label"], "Suspicious")
        self.assertEqual(incident["final_label"], "C2")
        self.assertEqual(incident["risk_level"], "high")
        self.assertEqual(incident["refined_confidence"], 0.86)
        self.assertIn("c2_beacon", incident["classification_reason"])
        self.assertEqual(incident["behavior_features"]["flow_count"], 48)
        self.assertIs(
            incident["behavior_features"]["interval_distribution"]["is_periodic"],
            True,
        )

    def test_scan_like_suspicious_bucket_upgrades_to_scan_incident(self):
        base_time = datetime(2026, 1, 1, 0, 0, 0)
        intervals = [0, 0.2, 1.4, 4.2, 4.4, 5.6, 8.4, 8.6]
        threats = [
            self._suspicious_flow(
                i,
                dst_port=22,
                start_time=(base_time + timedelta(seconds=offset)).isoformat(),
                packet_count=2,
                byte_count=900,
            )
            for i, offset in enumerate(intervals)
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        incident = incidents[0]
        self.assertEqual(incident["base_label"], "Suspicious")
        self.assertEqual(incident["final_label"], "Scan")
        self.assertEqual(incident["refined_confidence"], 0.82)
        self.assertIn("scan_burst", incident["classification_reason"])
        self.assertEqual(incident["behavior_features"]["flow_count"], 8)

    def test_non_suspicious_incident_preserves_base_label_with_behavior_fields(self):
        threats = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Exploit"},
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        incident = incidents[0]
        self.assertEqual(incident["base_label"], "Exploit")
        self.assertEqual(incident["final_label"], "Exploit")
        self.assertEqual(incident["refined_confidence"], 0.5)
        self.assertEqual(
            incident["classification_reason"],
            "behavior_rule: no_refinement",
        )
        self.assertEqual(incident["behavior_features"]["flow_count"], 1)

    def test_aggregate_incidents_groups_related_smb_findings(self):
        """Two threats with same (label, dst_ip, dst_port) → one incident."""
        threats = [
            {
                "id": "threat-001",
                "five_tuple": {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "10.0.0.10",
                    "dst_port": 445,
                    "protocol": "TCP",
                },
                "classification": {
                    "final_label": "Suspicious",
                    "evidence_signals": ["dst_port_445"],
                },
            },
            {
                "id": "threat-002",
                "five_tuple": {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "10.0.0.10",
                    "dst_port": 445,
                    "protocol": "TCP",
                },
                "classification": {
                    "final_label": "Suspicious",
                    "evidence_signals": ["dst_port_445"],
                },
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["supporting_threat_count"], 2)
        self.assertEqual(
            incidents[0]["supporting_threat_ids"], ["threat-001", "threat-002"]
        )
        self.assertEqual(incidents[0]["final_label"], "Suspicious")
        self.assertEqual(incidents[0]["risk_level"], "medium")

    def test_aggregate_incidents_separates_different_labels(self):
        """Threats with different labels should be in separate incidents."""
        threats = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Suspicious"},
            },
            {
                "id": "threat-002",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Exploit"},
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 2)

    def test_aggregate_incidents_separates_different_targets(self):
        """Threats toward different dst_ip:dst_port should be separate incidents."""
        threats = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Suspicious"},
            },
            {
                "id": "threat-002",
                "five_tuple": {"dst_ip": "10.0.0.20", "dst_port": 80},
                "classification": {"final_label": "Suspicious"},
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 2)

    def test_aggregate_incidents_collects_evidence_signals(self):
        """Evidence signals from all threats should be collected."""
        threats = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {
                    "final_label": "Suspicious",
                    "evidence_signals": ["dst_port_445", "smb_protocol"],
                },
            },
            {
                "id": "threat-002",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {
                    "final_label": "Suspicious",
                    "evidence_signals": ["dst_port_445", "lateral_movement"],
                },
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        self.assertEqual(
            sorted(incidents[0]["top_evidence_signals"]),
            ["dst_port_445", "lateral_movement", "smb_protocol"],
        )

    def test_aggregate_incidents_produces_primary_five_tuples(self):
        """Primary five-tuples should come from the first few threats."""
        threats = [
            {
                "id": f"threat-{i:03d}",
                "five_tuple": {"src_ip": f"10.0.0.{i}", "dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Suspicious"},
            }
            for i in range(5)
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["supporting_threat_count"], 5)
        self.assertEqual(len(incidents[0]["primary_five_tuples"]), 3)
        self.assertEqual(
            incidents[0]["primary_five_tuples"][0]["src_ip"], "10.0.0.0"
        )

    def test_aggregate_incidents_derives_risk_level(self):
        """Exploit/Malware/C2 → high; Suspicious/Scan/DDoS with count ≥ 2 → medium."""
        threats_high = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Exploit"},
            },
        ]
        threats_low = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 80},
                "classification": {"final_label": "Normal"},
            },
        ]

        incidents_high = aggregate_incidents(threats_high)
        incidents_low = aggregate_incidents(threats_low)

        self.assertEqual(incidents_high[0]["risk_level"], "high")
        self.assertEqual(incidents_low[0]["risk_level"], "low")

    def test_aggregate_incidents_sorts_by_count_descending(self):
        """Incidents with more supporting threats should come first."""
        threats = [
            {
                "id": f"scan-{i:03d}",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 80},
                "classification": {"final_label": "Scan"},
            }
            for i in range(3)
        ] + [
            {
                "id": "exploit-001",
                "five_tuple": {"dst_ip": "10.0.0.20", "dst_port": 445},
                "classification": {"final_label": "Exploit"},
            },
        ]

        incidents = aggregate_incidents(threats)

        # Scan incident (3 threats) should come before Exploit (1 threat)
        self.assertEqual(incidents[0]["final_label"], "Scan")
        self.assertEqual(incidents[0]["supporting_threat_count"], 3)
        self.assertEqual(incidents[1]["final_label"], "Exploit")
        self.assertEqual(incidents[1]["supporting_threat_count"], 1)

    def test_aggregate_incidents_empty_threats(self):
        """No threats → no incidents."""
        self.assertEqual(aggregate_incidents([]), [])

    def test_aggregate_incidents_stable_incident_id(self):
        """Same bucket key should produce the same incident_id."""
        threats_a = [
            {
                "id": "threat-001",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Suspicious"},
            },
        ]
        threats_b = [
            {
                "id": "threat-099",
                "five_tuple": {"dst_ip": "10.0.0.10", "dst_port": 445},
                "classification": {"final_label": "Suspicious"},
            },
        ]

        id_a = aggregate_incidents(threats_a)[0]["incident_id"]
        id_b = aggregate_incidents(threats_b)[0]["incident_id"]

        self.assertEqual(id_a, id_b)

    def test_incident_id_stays_stable_when_behavior_refines_label(self):
        base_time = datetime(2026, 1, 1, 0, 0, 0)
        unrefined_threats = [
            self._suspicious_flow(
                i,
                start_time=(base_time + timedelta(seconds=i * 4)).isoformat(),
                packet_count=8,
                byte_count=4096,
            )
            for i in range(3)
        ]
        refined_threats = [
            self._suspicious_flow(
                i,
                src_port=4444,
                start_time=(base_time + timedelta(seconds=i * 16.5)).isoformat(),
            )
            for i in range(48)
        ]

        unrefined_incident = aggregate_incidents(unrefined_threats)[0]
        refined_incident = aggregate_incidents(refined_threats)[0]

        self.assertEqual(unrefined_incident["base_label"], "Suspicious")
        self.assertEqual(unrefined_incident["final_label"], "Suspicious")
        self.assertEqual(refined_incident["base_label"], "Suspicious")
        self.assertEqual(refined_incident["final_label"], "C2")
        self.assertEqual(
            unrefined_incident["incident_id"],
            refined_incident["incident_id"],
        )

    def test_aggregate_incidents_handles_missing_fields_gracefully(self):
        """Missing five_tuple or classification should not crash."""
        threats = [
            {"id": "threat-001"},
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["supporting_threat_count"], 1)

    def test_aggregate_incidents_handles_non_dict_threat_entries(self):
        threats = [
            "malformed-threat",
            self._suspicious_flow(1, dst_ip="", dst_port=0),
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        incident = incidents[0]
        self.assertEqual(incident["base_label"], "Suspicious")
        self.assertEqual(incident["supporting_threat_count"], 2)
        self.assertEqual(incident["supporting_threat_ids"], [None, "threat-001"])
        self.assertEqual(incident["behavior_features"]["flow_count"], 2)

    def test_aggregate_incidents_handles_non_dict_nested_fields(self):
        threats = [
            {
                "id": "threat-001",
                "five_tuple": "not-a-five-tuple",
                "classification": "not-a-classification",
            },
        ]

        incidents = aggregate_incidents(threats)

        self.assertEqual(len(incidents), 1)
        incident = incidents[0]
        self.assertEqual(incident["base_label"], "Suspicious")
        self.assertEqual(incident["supporting_threat_ids"], ["threat-001"])
        self.assertEqual(incident["primary_five_tuples"], [])
        self.assertEqual(incident["behavior_features"]["flow_count"], 1)


if __name__ == "__main__":
    unittest.main()
