import importlib
import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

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

    def test_get_edges_filters_inventory_to_currently_routable_edges(self):
        async def run_test():
            payload = [
                {"edge_id": "edge1", "display_name": "Edge 1"},
                {"edge_id": "edge2", "display_name": "Edge 2"},
                {"edge_id": "edge3", "display_name": "Edge 3"},
            ]

            with patch.object(main.central_agent_client, "list_edges", return_value=payload), patch.dict(
                main.EDGE_URL_MAP,
                {
                    "edge1": "http://edge-agent:8002",
                },
                clear=True,
            ):
                response = await main.get_edges()

            self.assertEqual(response, [{"edge_id": "edge1", "display_name": "Edge 1"}])

        import asyncio

        asyncio.run(run_test())

    def test_get_edges_includes_runtime_discovered_edges_without_archive_rows(self):
        async def run_test():
            payload = [
                {
                    "edge_id": "edge1",
                    "display_name": "Edge 1",
                    "status": "online",
                    "location": "Central Archive",
                    "last_reported_at": "2026-04-07T08:00:00Z",
                    "threat_count": 2,
                    "risk_level": "high",
                }
            ]

            with patch.object(main.central_agent_client, "list_edges", return_value=payload), patch.object(
                main,
                "resolve_runtime_edge_url_map",
                AsyncMock(
                    return_value={
                        "edge1": "http://edge-agent:8002",
                        "edge2": "http://edge-agent-edge2:8002",
                        "edge3": "http://edge-agent-edge3:8002",
                    }
                ),
            ):
                response = await main.get_edges()

            self.assertEqual([item["edge_id"] for item in response], ["edge1", "edge2", "edge3"])
            self.assertEqual(response[0]["threat_count"], 2)
            self.assertEqual(response[1]["status"], "online")
            self.assertEqual(response[1]["threat_count"], 0)
            self.assertEqual(response[1]["risk_level"], "unknown")
            self.assertEqual(response[2]["display_name"], "Edge3")

        import asyncio

        asyncio.run(run_test())

    def test_central_client_list_edges_prefers_latest_report_risk_over_inventory_summary(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        inventory_payload = {
            "edges": [
                {
                    "edge_id": "edge1",
                    "latest_reported_at": "2026-05-10T09:00:00Z",
                    "threat_count": 0,
                    "risk_level": "low",
                }
            ]
        }
        latest_report_payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-latest",
            "reported_at": "2026-05-10T09:05:00Z",
            "report": {
                "summary": {
                    "headline": "SMB exploit grouped on edge1",
                    "risk_level": "high",
                },
                "statistics": {
                    "total_packets": 128,
                    "total_flows": 12,
                    "anomaly_flows_detected": 3,
                },
                "metrics": {
                    "bandwidth_saved_percent": 81.4,
                },
                "incidents": [
                    {
                        "incident_id": "incident-edge1-latest",
                        "headline": "SMB exploit grouped on edge1",
                        "final_label": "Exploit",
                        "risk_level": "high",
                        "supporting_threat_count": 3,
                    }
                ],
                "threats": [],
            },
        }

        with patch.object(client, "_get", side_effect=[inventory_payload, latest_report_payload]):
            response = client.list_edges()

        self.assertEqual(response[0]["edge_id"], "edge1")
        self.assertEqual(response[0]["threat_count"], 3)
        self.assertEqual(response[0]["risk_level"], "high")
        self.assertEqual(response[0]["last_reported_at"], "2026-05-10T09:05:00Z")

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

    def test_chat_proxy_forwards_request_to_central_agent(self):
        payload = {
            "message_id": "chat-001",
            "reply": "Inspect edge1 first.",
            "analysis": {"summary": "Inspect edge1 first."},
            "timestamp": "2026-05-12T08:00:00Z",
            "degraded": False,
        }

        with patch.object(main.central_agent_client, "chat", return_value=payload) as mocked:
            response = main.chat_proxy(
                main.ChatProxyRequest(
                    message="What should I inspect?",
                    scope="edge",
                    edge_id="edge1",
                )
            )

        mocked.assert_called_once_with(
            {
                "message": "What should I inspect?",
                "scope": "edge",
                "edge_id": "edge1",
            }
        )
        self.assertEqual(response, payload)

    def test_central_client_chat_marks_degraded_http_status_error(self):
        response = httpx.Response(503, request=httpx.Request("POST", "http://central/api/v1/chat"))
        error = httpx.HTTPStatusError("503", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_post", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.chat({"message": "status?", "scope": "network"})

        self.assertTrue(payload["degraded"])
        self.assertIn("中心研判服务", payload["reply"])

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

    def test_get_cases_forwards_status_filter(self):
        async def run_test():
            payload = [
                {
                    "case_id": "case-queued",
                    "primary_event_id": "event-queued",
                    "status": "needs_human_review",
                    "priority": "high",
                    "edge_ids": ["edge1"],
                    "opened_at": "2026-05-01T08:00:00Z",
                    "updated_at": "2026-05-01T08:05:00Z",
                    "final_label": None,
                    "final_confidence": None,
                    "resolution_reason": "Needs analyst confirmation",
                }
            ]

            with patch.object(main.central_agent_client, "list_cases", return_value=payload) as mocked:
                response = await main.get_cases(status="needs_human_review")

            mocked.assert_called_once_with(status="needs_human_review")
            self.assertEqual(response[0]["status"], "needs_human_review")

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

    def test_request_case_human_review_forwards_payload(self):
        async def run_test():
            payload = {
                "status": "queued",
                "case": {
                    "case_id": "case-001",
                    "primary_event_id": "event-001",
                    "status": "needs_human_review",
                    "priority": "high",
                    "edge_ids": ["edge1"],
                    "opened_at": "2026-05-01T08:00:00Z",
                    "updated_at": "2026-05-01T08:05:00Z",
                    "final_label": None,
                    "final_confidence": None,
                    "resolution_reason": "Needs analyst confirmation",
                },
                "correction": None,
            }

            with patch.object(
                main.central_agent_client,
                "request_case_human_review",
                return_value=payload,
            ) as mocked:
                response = await main.request_case_human_review(
                    "case-001",
                    main.HumanReviewQueueBody(reason="Needs analyst confirmation"),
                )

            mocked.assert_called_once_with(
                "case-001",
                {"reason": "Needs analyst confirmation"},
            )
            self.assertEqual(response["status"], "queued")
            self.assertEqual(response["case"]["status"], "needs_human_review")

        import asyncio

        asyncio.run(run_test())

    def test_submit_case_human_review_forwards_payload(self):
        async def run_test():
            payload = {
                "status": "recorded",
                "case": {
                    "case_id": "case-001",
                    "primary_event_id": "event-001",
                    "status": "dismissed",
                    "priority": "high",
                    "edge_ids": ["edge1"],
                    "opened_at": "2026-05-01T08:00:00Z",
                    "updated_at": "2026-05-01T08:08:00Z",
                    "final_label": "Benign",
                    "final_confidence": 1.0,
                    "resolution_reason": "Known update job",
                },
                "correction": {
                    "record_id": "corr-001",
                    "case_id": "case-001",
                    "event_id": "event-001",
                    "edge_id": "edge1",
                    "flow_id": "flow-001",
                    "edge_label": "Botnet",
                    "edge_confidence": 0.76,
                    "central_label": "Benign",
                    "central_confidence": 1.0,
                    "correction_reason": "Known update job",
                    "review_notes": "Matched maintenance window.",
                    "initial_evidence_summary": {},
                    "retrieved_context_summary": {},
                    "model_versions": {"reviewer": "analyst"},
                    "review_status": "human_reviewed",
                    "created_at": "2026-05-01T08:08:00Z",
                },
            }

            with patch.object(
                main.central_agent_client,
                "submit_case_human_review",
                return_value=payload,
            ) as mocked:
                response = await main.submit_case_human_review(
                    "case-001",
                    main.HumanReviewSubmissionBody(
                        final_label="Benign",
                        reason="Known update job",
                        notes="Matched maintenance window.",
                    ),
                )

            mocked.assert_called_once_with(
                "case-001",
                {
                    "final_label": "Benign",
                    "reason": "Known update job",
                    "notes": "Matched maintenance window.",
                },
            )
            self.assertEqual(response["status"], "recorded")
            self.assertEqual(response["correction"]["review_status"], "human_reviewed")

        import asyncio

        asyncio.run(run_test())

    def test_get_observability_summary_forwards_central_summary(self):
        async def run_test():
            payload = {
                "generated_at": "2026-05-01T08:00:00Z",
                "case_count_by_status": {"resolved": 2},
                "timeline_event_count_by_agent_role": {"review": 3},
                "timeline_event_count_by_type": {"case_reviewed": 3},
                "timeline_event_count_by_role_and_type": {"review": {"case_reviewed": 3}},
                "action_count_by_status": {"sent": 1},
                "action_failure_rate": 0.0,
                "review_decision_latency_ms_avg": 1200,
            }

            with patch.object(
                main.central_agent_client,
                "get_observability_summary",
                return_value=payload,
            ) as mocked:
                response = await main.get_observability_summary()

            mocked.assert_called_once_with()
            self.assertEqual(response["case_count_by_status"]["resolved"], 2)
            self.assertEqual(response["review_decision_latency_ms_avg"], 1200)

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

    def test_list_cases_passes_status_query_to_central(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {"cases": [{"case_id": "case-queued", "status": "needs_human_review"}]}

        with patch.object(client, "_get", return_value=payload) as mocked:
            cases = client.list_cases(status="needs_human_review")

        mocked.assert_called_once_with("/api/v1/cases?status=needs_human_review")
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

    def test_get_observability_summary_reads_central_endpoint(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {
            "generated_at": "2026-05-01T08:00:00Z",
            "case_count_by_status": {"resolved": 1},
            "timeline_event_count_by_agent_role": {"edge": 1},
            "timeline_event_count_by_type": {"event_ingested": 1},
            "timeline_event_count_by_role_and_type": {"edge": {"event_ingested": 1}},
            "action_count_by_status": {},
            "action_failure_rate": 0.0,
            "review_decision_latency_ms_avg": None,
        }

        with patch.object(client, "_get", return_value=payload) as mocked:
            summary = client.get_observability_summary()

        mocked.assert_called_once_with("/api/v1/observability/summary")
        self.assertEqual(summary, payload)

    def test_get_observability_summary_returns_empty_contract_when_central_unavailable(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))

        with patch.object(client, "_get", side_effect=httpx.ConnectError("down")):
            summary = client.get_observability_summary()

        self.assertEqual(summary["case_count_by_status"], {})
        self.assertEqual(summary["timeline_event_count_by_agent_role"], {})
        self.assertEqual(summary["action_count_by_status"], {})
        self.assertEqual(summary["action_failure_rate"], 0.0)
        self.assertIsNone(summary["review_decision_latency_ms_avg"])

    def test_request_case_human_review_posts_expected_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {"status": "queued"}

        with patch.object(client, "_post", return_value=payload) as mocked:
            response = client.request_case_human_review(
                "case-001",
                {"reason": "Needs analyst confirmation"},
            )

        mocked.assert_called_once_with(
            "/api/v1/cases/case-001/human-review/request",
            payload={"reason": "Needs analyst confirmation"},
        )
        self.assertEqual(response["status"], "queued")

    def test_submit_case_human_review_posts_expected_payload(self):
        client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))
        payload = {"status": "recorded"}

        with patch.object(client, "_post", return_value=payload) as mocked:
            response = client.submit_case_human_review(
                "case-001",
                {
                    "final_label": "Benign",
                    "reason": "Known update job",
                    "notes": "Matched maintenance window.",
                },
            )

        mocked.assert_called_once_with(
            "/api/v1/cases/case-001/human-review",
            payload={
                "final_label": "Benign",
                "reason": "Known update job",
                "notes": "Matched maintenance window.",
            },
        )
        self.assertEqual(response["status"], "recorded")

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


class HttpStatusErrorFallbackTests(unittest.TestCase):
    """Regression tests: httpx.HTTPStatusError must follow the same degraded
    path as httpx.RequestError so that 4xx/5xx responses do not escape the
    fallback boundary."""

    def test_central_client_list_edges_falls_back_on_http_status_error(self):
        response = httpx.Response(503, request=httpx.Request("GET", "http://central/api/v1/edges"))
        error = httpx.HTTPStatusError("503", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.list_edges()

        self.assertTrue(payload)  # fallback data returned, not exception

    def test_central_client_get_case_returns_unavailable_shape_on_http_status_error(self):
        response = httpx.Response(404, request=httpx.Request("GET", "http://central/api/v1/cases/case-1"))
        error = httpx.HTTPStatusError("404", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.get_case("case-1")

        self.assertEqual(payload["status"], "unavailable")

    def test_central_client_list_cases_returns_empty_on_http_status_error(self):
        response = httpx.Response(500, request=httpx.Request("GET", "http://central/api/v1/cases"))
        error = httpx.HTTPStatusError("500", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.list_cases()

        self.assertEqual(payload, [])

    def test_central_client_trigger_case_review_returns_unavailable_on_http_status_error(self):
        response = httpx.Response(502, request=httpx.Request("POST", "http://central/api/v1/cases/case-1/review"))
        error = httpx.HTTPStatusError("502", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_post", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.trigger_case_review("case-1")

        self.assertEqual(payload["decision"], "unavailable")

    def test_central_client_list_corrections_returns_empty_on_http_status_error(self):
        response = httpx.Response(503, request=httpx.Request("GET", "http://central/api/v1/corrections"))
        error = httpx.HTTPStatusError("503", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.list_corrections()

        self.assertEqual(payload, [])

    def test_central_client_get_latest_report_returns_mock_on_http_status_error(self):
        response = httpx.Response(500, request=httpx.Request("GET", "http://central/api/v1/edges/edge1/reports/latest"))
        error = httpx.HTTPStatusError("500", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.get_latest_report("edge1")

        self.assertIn("edge_id", payload)

    def test_central_client_list_edge_reports_returns_mock_on_http_status_error(self):
        response = httpx.Response(503, request=httpx.Request("GET", "http://central/api/v1/edges/edge1/reports"))
        error = httpx.HTTPStatusError("503", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.list_edge_reports("edge1")

        self.assertTrue(isinstance(payload, list))

    def test_central_client_analyze_edge_returns_mock_on_http_status_error(self):
        response = httpx.Response(500, request=httpx.Request("POST", "http://central/api/v1/edges/edge1/analyze"))
        error = httpx.HTTPStatusError("500", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_post", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.analyze_edge("edge1")

        self.assertIn("edge_id", payload)

    def test_central_client_analyze_network_returns_mock_on_http_status_error(self):
        response = httpx.Response(503, request=httpx.Request("POST", "http://central/api/v1/network/analyze"))
        error = httpx.HTTPStatusError("503", request=response.request, response=response)

        with patch.object(central_client.CentralAgentClient, "_post", side_effect=error):
            client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
            payload = client.analyze_network()

        self.assertIn("analysis_id", payload)

    def test_process_detection_marks_failed_on_edge_agent_http_status_error(self):
        """When edge-agent is unavailable, the task must fail without a synthetic result."""
        import asyncio

        task_id = "test-http-status-fallback"
        original_size = 1024

        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        file_path = Path(tmpdir.name) / "test-pcap-dummy.pcap"
        file_path.write_text("dummy")

        main.tasks[task_id] = {
            "status": "pending",
            "stage": "pending",
            "progress": 0,
            "message": "",
            "filename": "test.pcap",
            "original_size": original_size,
            "created_at": "2026-04-15T00:00:00Z",
        }

        error_response = httpx.Response(503, request=httpx.Request("POST", "http://edge-agent:8002/api/detect"))
        status_error = httpx.HTTPStatusError("503", request=error_response.request, response=error_response)

        with patch("app.main.httpx.post", side_effect=status_error):
            asyncio.run(main.process_detection(task_id, file_path, original_size, "http://edge-agent:8002"))

        self.assertEqual(main.tasks[task_id]["status"], "failed")
        self.assertEqual(main.tasks[task_id]["stage"], "failed")
        self.assertNotIn("result", main.tasks[task_id])
        self.assertIn("503", main.tasks[task_id]["message"])
        main.tasks.pop(task_id, None)


class IncidentAwareMappingTests(unittest.TestCase):
    def test_build_detection_result_from_archive_maps_incidents(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-001",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "total_packets": 128,
                    "total_flows": 12,
                    "anomaly_flows_detected": 5,
                },
                "metrics": {
                    "bandwidth_saved_percent": 81.4,
                },
                "incidents": [
                    {
                        "incident_id": "incident-001",
                        "headline": "Suspicious activity toward 10.0.0.10:445",
                        "final_label": "Suspicious",
                        "risk_level": "high",
                        "supporting_threat_count": 5,
                        "supporting_threat_ids": ["threat-001", "threat-002"],
                        "top_evidence_signals": ["dst_port_445", "smb_exploit_pattern"],
                        "primary_five_tuples": [{"src_ip": "10.0.0.1", "dst_ip": "10.0.0.10", "dst_port": 445}],
                        "rationale": "5 related SMB exploit flows grouped together.",
                    }
                ],
                "threats": [],
            },
        }

        result = central_client.build_detection_result_from_archive(payload)

        self.assertEqual(len(result["incidents"]), 1)
        incident = result["incidents"][0]
        self.assertEqual(incident["incident_id"], "incident-001")
        self.assertEqual(incident["headline"], "Suspicious activity toward 10.0.0.10:445")
        self.assertEqual(incident["final_label"], "Suspicious")
        self.assertEqual(incident["risk_level"], "high")
        self.assertEqual(incident["supporting_threat_count"], 5)
        self.assertEqual(incident["supporting_threat_ids"], ["threat-001", "threat-002"])
        self.assertIn("dst_port_445", incident["top_evidence_signals"])

    def test_build_detection_result_from_archive_handles_missing_incidents(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-002",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "total_packets": 64,
                    "total_flows": 8,
                    "anomaly_flows_detected": 0,
                },
                "metrics": {
                    "bandwidth_saved_percent": 90.0,
                },
                "threats": [],
            },
        }

        result = central_client.build_detection_result_from_archive(payload)

        self.assertEqual(result["incidents"], [])

    def test_build_detection_result_from_archive_normalizes_missing_incident_label(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-003",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "total_packets": 32,
                    "total_flows": 4,
                    "anomaly_flows_detected": 1,
                },
                "metrics": {
                    "bandwidth_saved_percent": 90.0,
                },
                "incidents": [
                    {
                        "incident_id": "incident-null-label",
                        "headline": "Unknown activity toward 10.0.0.10:445",
                        "final_label": None,
                        "risk_level": "medium",
                        "supporting_threat_count": 1,
                        "supporting_threat_ids": [],
                        "top_evidence_signals": [],
                        "primary_five_tuples": [],
                        "rationale": None,
                    }
                ],
                "threats": [],
            },
        }

        result = central_client.build_detection_result_from_archive(payload)

        self.assertEqual(result["incidents"][0]["final_label"], "Unknown")
        self.assertEqual(result["incidents"][0]["rationale"], "")

    def test_build_detection_result_from_archive_rehydrates_edge_classification_from_evidence(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-004",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "total_packets": 64,
                    "total_flows": 8,
                    "anomaly_flows_detected": 1,
                },
                "metrics": {
                    "bandwidth_saved_percent": 84.0,
                },
                "incidents": [],
                "threats": [
                    {
                        "threat_id": "threat-001",
                        "title": "ignored-title",
                        "severity": "low",
                        "confidence": 0.2,
                        "summary": "ignored-summary",
                        "evidence": {
                            "five_tuple": {
                                "src_ip": "10.0.0.1",
                                "dst_ip": "10.0.0.10",
                                "src_port": 12345,
                                "dst_port": 445,
                                "protocol": "TCP",
                            },
                            "edge_classification": {
                                "primary_label": "Suspicious",
                                "secondary_label": "SMB exploit",
                                "confidence": 0.91,
                                "model": "Qwen3.5-0.8B",
                            },
                        },
                    }
                ],
            },
        }

        result = central_client.build_detection_result_from_archive(payload)

        classification = result["threats"][0]["classification"]
        self.assertEqual(classification["primary_label"], "Suspicious")
        self.assertEqual(classification["secondary_label"], "SMB exploit")
        self.assertEqual(classification["confidence"], 0.91)
        self.assertEqual(classification["model"], "Qwen3.5-0.8B")

    def test_build_edge_latest_report_prefers_incident_headline(self):
        payload = {
            "edge_id": "edge1",
            "report_id": "edge1-report-001",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "anomaly_flows_detected": 3,
                    "total_flows": 10,
                    "total_packets": 100,
                },
                "metrics": {"bandwidth_saved_percent": 80.0},
                "incidents": [
                    {
                        "incident_id": "inc-1",
                        "headline": "SMB exploit detected on edge1",
                        "final_label": "Exploit",
                        "risk_level": "high",
                        "supporting_threat_count": 3,
                    }
                ],
                "threats": [],
            },
        }

        result = central_client.build_edge_latest_report(payload)

        self.assertEqual(result["summary"]["headline"], "SMB exploit detected on edge1")

    def test_build_edge_latest_report_falls_back_when_no_incidents(self):
        payload = {
            "edge_id": "edge2",
            "report_id": "edge2-report-001",
            "reported_at": "2026-04-17T08:00:00Z",
            "report": {
                "meta": {},
                "statistics": {
                    "anomaly_flows_detected": 2,
                    "total_flows": 10,
                    "total_packets": 100,
                },
                "metrics": {"bandwidth_saved_percent": 75.0},
                "summary": {"headline": "2 alerts on edge2"},
                "threats": [],
            },
        }

        result = central_client.build_edge_latest_report(payload)

        self.assertEqual(result["summary"]["headline"], "2 alerts on edge2")
