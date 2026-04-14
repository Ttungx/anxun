import importlib
import logging
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


with patch("pathlib.Path.mkdir", return_value=None):
    main = importlib.import_module("app.main")
    central_client = importlib.import_module("app.central_client")


class ControlPlaneApiTests(unittest.TestCase):
    def test_get_edges_proxies_control_plane_inventory(self):
        async def run_test():
            payload = [
                {
                    "edge_id": "edge1",
                    "display_name": "Edge 1",
                    "status": "online",
                    "location": "Lab A",
                    "last_reported_at": "2026-04-07T08:00:00Z",
                    "threat_count": 2,
                    "risk_level": "high",
                }
            ]

            with patch.object(main.central_agent_client, "list_edges", return_value=payload):
                response = await main.get_edges()

            self.assertEqual(response, payload)

        import asyncio

        asyncio.run(run_test())

    def test_get_latest_edge_report_returns_selected_edge_intel(self):
        async def run_test():
            payload = {
                "edge_id": "edge1",
                "report_id": "edge1-report-001",
                "generated_at": "2026-04-07T08:00:00Z",
                "summary": {
                    "headline": "2 threats detected",
                    "risk_level": "high",
                    "threat_count": 2,
                    "bandwidth_saved_percent": 81.4,
                },
                "report": {
                    "meta": {
                        "task_id": "edge1-task-1",
                        "timestamp": "2026-04-07T08:00:00Z",
                        "agent_version": "edge-agent-v1",
                        "processing_time_ms": 1420,
                    },
                    "statistics": {
                        "total_packets": 128,
                        "total_flows": 12,
                        "normal_flows_dropped": 10,
                        "anomaly_flows_detected": 2,
                        "svm_filter_rate": "83.33%",
                        "bandwidth_reduction": "81.4%",
                    },
                    "threats": [],
                    "metrics": {
                        "original_pcap_size_bytes": 4096,
                        "json_output_size_bytes": 762,
                        "bandwidth_saved_percent": 81.4,
                    },
                },
            }

            with patch.object(main.central_agent_client, "get_latest_report", return_value=payload):
                response = await main.get_latest_edge_report("edge1")

            self.assertEqual(response["edge_id"], "edge1")
            self.assertEqual(response["summary"]["risk_level"], "high")

        import asyncio

        asyncio.run(run_test())

    def test_get_edge_reports_returns_history_for_selected_edge(self):
        async def run_test():
            payload = [
                {
                    "edge_id": "edge1",
                    "report_id": "edge1-report-001",
                    "generated_at": "2026-04-07T08:00:00Z",
                    "summary": {
                        "headline": "2 threats detected",
                        "risk_level": "high",
                        "threat_count": 2,
                        "bandwidth_saved_percent": 81.4,
                    },
                    "report": {
                        "meta": {
                            "task_id": "edge1-task-1",
                            "timestamp": "2026-04-07T08:00:00Z",
                            "agent_version": "edge-agent-v1",
                            "processing_time_ms": 1420,
                        },
                        "statistics": {
                            "total_packets": 128,
                            "total_flows": 12,
                            "normal_flows_dropped": 10,
                            "anomaly_flows_detected": 2,
                            "svm_filter_rate": "83.33%",
                            "bandwidth_reduction": "81.4%",
                        },
                        "threats": [],
                        "metrics": {
                            "original_pcap_size_bytes": 4096,
                            "json_output_size_bytes": 762,
                            "bandwidth_saved_percent": 81.4,
                        },
                    },
                }
            ]

            with patch.object(main.central_agent_client, "list_edge_reports", return_value=payload):
                response = await main.get_edge_reports("edge1")

            self.assertEqual(len(response), 1)
            self.assertEqual(response[0]["report_id"], "edge1-report-001")

        import asyncio

        asyncio.run(run_test())

    def test_post_network_analyze_returns_central_analysis(self):
        async def run_test():
            payload = {
                "analysis_id": "network-analysis-001",
                "generated_at": "2026-04-07T09:00:00Z",
                "summary": {
                    "edge_count": 2,
                    "edges_with_alerts": 1,
                    "total_threats": 3,
                    "highest_risk_edge": "edge2",
                    "recommended_action": "Escalate edge2 for review",
                },
                "edges": [
                    {
                        "edge_id": "edge1",
                        "display_name": "Edge 1",
                        "threat_count": 0,
                        "risk_level": "low",
                        "generated_at": "2026-04-07T08:55:00Z",
                    },
                    {
                        "edge_id": "edge2",
                        "display_name": "Edge 2",
                        "threat_count": 3,
                        "risk_level": "high",
                        "generated_at": "2026-04-07T08:58:00Z",
                    },
                ],
            }

            with patch.object(main.central_agent_client, "analyze_network", return_value=payload):
                response = await main.analyze_network()

            self.assertEqual(response["summary"]["highest_risk_edge"], "edge2")

        import asyncio

        asyncio.run(run_test())

    def test_post_network_analyze_forwards_selected_edge_ids(self):
        async def run_test():
            payload = {
                "analysis_id": "network-analysis-501",
                "generated_at": "2026-04-14T11:00:00Z",
                "summary": {
                    "edge_count": 1,
                    "edges_with_alerts": 1,
                    "total_threats": 2,
                    "highest_risk_edge": "edge2",
                    "recommended_action": "Review edge2 first",
                },
                "edges": [
                    {
                        "edge_id": "edge2",
                        "display_name": "Edge 2",
                        "threat_count": 2,
                        "risk_level": "high",
                        "generated_at": "2026-04-14T10:58:00Z",
                    }
                ],
            }

            with patch.object(main.central_agent_client, "analyze_network", return_value=payload) as mocked:
                response = await main.analyze_network(main.NetworkAnalyzeBody(edge_ids=["edge2"]))

            mocked.assert_called_once_with(edge_ids=["edge2"])
            self.assertEqual(response["edges"][0]["edge_id"], "edge2")

        import asyncio

        asyncio.run(run_test())

    def test_get_cases_returns_case_summaries(self):
        async def run_test():
            payload = [
                {
                    "case_id": "case-001",
                    "primary_event_id": "event-001",
                    "status": "investigating",
                    "priority": "high",
                    "edge_ids": ["edge1"],
                    "opened_at": "2026-04-07T09:00:00Z",
                    "updated_at": "2026-04-07T09:05:00Z",
                    "final_label": None,
                    "final_confidence": None,
                    "resolution_reason": None,
                }
            ]

            with patch.object(main.central_agent_client, "list_cases", return_value=payload):
                response = await main.get_cases()

            self.assertEqual(len(response), 1)
            self.assertEqual(response[0]["case_id"], "case-001")
            self.assertEqual(response[0]["status"], "investigating")

        import asyncio

        asyncio.run(run_test())

    def test_get_case_returns_case_detail(self):
        async def run_test():
            payload = {
                "case_id": "case-001",
                "primary_event_id": "event-001",
                "status": "investigating",
                "priority": "high",
                "edge_ids": ["edge1"],
                "opened_at": "2026-04-07T09:00:00Z",
                "updated_at": "2026-04-07T09:05:00Z",
                "final_label": None,
                "final_confidence": None,
                "resolution_reason": None,
                "correlation_summary": {},
                "events": [],
                "timeline": [],
                "review": {"decision": "request_more_context"},
            }

            with patch.object(main.central_agent_client, "get_case", return_value=payload):
                response = await main.get_case("case-001")

            self.assertEqual(response["case_id"], "case-001")
            self.assertEqual(response["review"]["decision"], "request_more_context")

        import asyncio

        asyncio.run(run_test())

    def test_post_case_review_triggers_central_review(self):
        async def run_test():
            payload = {
                "case_id": "case-001",
                "decision": "resolved",
                "final_label": "C2",
                "final_confidence": 0.91,
                "reason": "Cross-edge correlation confirmed",
                "context": {"edge_count": 2},
            }

            with patch.object(main.central_agent_client, "trigger_case_review", return_value=payload):
                response = await main.review_case("case-001")

            self.assertEqual(response["case_id"], "case-001")
            self.assertEqual(response["decision"], "resolved")

        import asyncio

        asyncio.run(run_test())

    def test_get_corrections_returns_recent_records(self):
        async def run_test():
            payload = [
                {
                    "record_id": "corr-001",
                    "case_id": "case-001",
                    "event_id": "event-001",
                    "edge_id": "edge1",
                    "flow_id": "flow-001",
                    "edge_label": "Botnet",
                    "edge_confidence": 0.76,
                    "central_label": "C2",
                    "central_confidence": 0.91,
                    "correction_reason": "Cross-edge evidence contradicts local label",
                    "initial_evidence_summary": {"edge_label": "Botnet"},
                    "retrieved_context_summary": {"peer_edges": ["edge2"]},
                    "model_versions": {"edge": "edge-v1", "central": "central-v2"},
                    "review_status": "confirmed",
                    "created_at": "2026-04-07T09:06:00Z",
                }
            ]

            with patch.object(main.central_agent_client, "list_corrections", return_value=payload):
                response = await main.get_corrections()

            self.assertEqual(len(response), 1)
            self.assertEqual(response[0]["record_id"], "corr-001")
            self.assertEqual(response[0]["central_label"], "C2")

        import asyncio

        asyncio.run(run_test())


class CentralArchiveMappingTests(unittest.TestCase):
    def test_build_detection_result_from_archive_preserves_central_reporting_meta(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-001",
            "reported_at": "2026-04-07T08:00:00Z",
            "report": {
                "meta": {
                    "central_reporting": {
                        "status": "uploaded",
                        "central_url": "http://central-agent:8003",
                        "central_report_id": "edge1-report-001",
                    }
                },
                "statistics": {
                    "total_packets": 128,
                    "total_flows": 12,
                    "anomaly_flows_detected": 2,
                },
                "metrics": {
                    "bandwidth_saved_percent": 81.4,
                },
                "threats": [],
            },
        }

        result = central_client.build_detection_result_from_archive(payload)

        self.assertEqual(result["meta"]["central_reporting"]["status"], "uploaded")
        self.assertEqual(
            result["meta"]["central_reporting"]["central_report_id"],
            "edge1-report-001",
        )

    def test_list_cases_accepts_top_level_list_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = [
            {
                "case_id": "case-001",
                "status": "investigating",
            }
        ]

        with patch.object(client, "_get", return_value=payload):
            cases = client.list_cases()

        self.assertEqual(cases, payload)

    def test_list_cases_accepts_wrapped_dict_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {
            "cases": [
                {
                    "case_id": "case-001",
                    "status": "investigating",
                }
            ]
        }

        with patch.object(client, "_get", return_value=payload):
            cases = client.list_cases()

        self.assertEqual(cases, payload["cases"])

    def test_list_corrections_accepts_top_level_list_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = [
            {
                "record_id": "corr-001",
                "case_id": "case-001",
            }
        ]

        with patch.object(client, "_get", return_value=payload):
            corrections = client.list_corrections()

        self.assertEqual(corrections, payload)

    def test_list_corrections_accepts_wrapped_dict_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {
            "records": [
                {
                    "record_id": "corr-001",
                    "case_id": "case-001",
                }
            ]
        }

        with patch.object(client, "_get", return_value=payload):
            corrections = client.list_corrections()

        self.assertEqual(corrections, payload["records"])

    def test_network_analyze_filters_edge_cards_to_selected_edge_ids(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))

        analysis_payload = {
            "analysis_id": "network-analysis-401",
            "edge_ids": ["edge1", "edge3"],
            "analysis": {
                "summary": "network summary",
                "recommended_actions": ["focus on edge1 and edge3"],
            },
        }
        edge_inventory_payload = {
            "edges": [
                {"edge_id": "edge1"},
                {"edge_id": "edge2"},
                {"edge_id": "edge3"},
            ]
        }

        def build_mock_latest_report(edge_id: str) -> dict:
            return {
                "edge_id": edge_id,
                "report_id": f"{edge_id}-report-latest",
                "generated_at": "2026-04-14T10:00:00Z",
                "summary": {
                    "headline": "Mock report",
                    "risk_level": "low",
                    "threat_count": 0,
                    "bandwidth_saved_percent": 80.0,
                },
                "report": {
                    "meta": {"task_id": f"{edge_id}-task"},
                    "statistics": {"total_packets": 100, "total_flows": 10},
                    "threats": [],
                    "metrics": {"bandwidth_saved_percent": 80.0},
                },
            }

        with patch.object(client, "_post", return_value=analysis_payload), patch.object(
            client,
            "_get",
            side_effect=[edge_inventory_payload, build_mock_latest_report("edge1"), build_mock_latest_report("edge3")],
        ):
            response = client.analyze_network()

        returned_edge_ids = [edge["edge_id"] for edge in response["edges"]]
        self.assertEqual(returned_edge_ids, ["edge1", "edge3"])

    def test_get_case_preserves_multi_edge_case_detail_shape(self):
        async def run_test():
            payload = {
                "case_id": "case-401",
                "primary_event_id": "event-401",
                "status": "investigating",
                "priority": "high",
                "edge_ids": ["edge1", "edge2"],
                "opened_at": "2026-04-14T10:00:00Z",
                "updated_at": "2026-04-14T10:05:00Z",
                "final_label": None,
                "final_confidence": None,
                "resolution_reason": None,
                "correlation_summary": {"edge_count": 2, "edge_ids": ["edge1", "edge2"]},
                "events": [],
                "timeline": [],
                "review": {"decision": "request_more_context"},
            }

            with patch.object(main.central_agent_client, "get_case", return_value=payload):
                response = await main.get_case("case-401")

            self.assertEqual(response["edge_ids"], ["edge1", "edge2"])
            self.assertEqual(response["correlation_summary"]["edge_count"], 2)

        import asyncio

        asyncio.run(run_test())
