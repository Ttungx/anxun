import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def build_report_payload(edge_id: str, report_id: str) -> dict:
    return {
        "edge_id": edge_id,
        "report_id": report_id,
        "source": "edge-agent",
        "intel": {
            "summary": {"headline": "Suspicious traffic detected"},
            "threats": [
                {
                    "threat_id": "threat-001",
                    "title": "Beaconing pattern",
                    "severity": "high",
                    "confidence": 0.91,
                    "category": "c2",
                    "summary": "Periodic outbound callbacks observed",
                    "evidence": {
                        "five_tuple": {
                            "src_ip": "10.0.0.5",
                            "dst_ip": "8.8.8.8",
                            "src_port": 50123,
                            "dst_port": 443,
                            "protocol": "TCP",
                        }
                    },
                }
            ],
            "statistics": {"total_flows": 12, "anomaly_flows_detected": 1},
            "metrics": {"bandwidth_saved_percent": 78.5},
            "tags": ["lab"],
            "context": {"site": "rack-a"},
        },
    }


def build_event_payload(edge_id: str, event_id: str, *, edge_label: str = "Botnet") -> dict:
    return {
        "edge_id": edge_id,
        "event_id": event_id,
        "flow_id": f"flow-{event_id}",
        "session_id": f"session-{event_id}",
        "source": "edge-agent",
        "event": {
            "identity": {
                "event_id": event_id,
                "edge_id": edge_id,
                "flow_id": f"flow-{event_id}",
                "session_id": f"session-{event_id}",
            },
            "edge_assessment": {
                "edge_label": edge_label,
                "edge_confidence": 0.88,
            },
            "lightweight_evidence": {"key_tokens": ["dns", "txt"]},
            "retrieval_handle": {
                "evidence_id": f"evidence-{event_id}",
                "available_levels": ["summary_plus"],
            },
        },
    }


class CentralAgentApiTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "central-agent.db"
        os.environ["CENTRAL_AGENT_DB_PATH"] = str(self.db_path)
        sys.modules.pop("app.main", None)
        self.main = importlib.import_module("app.main")
        self.main.store = self.main.ReportStore(str(self.db_path))

        import asyncio

        asyncio.run(self.main.startup_event())

    def tearDown(self):
        sys.modules.pop("app.main", None)
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        self.tmpdir.cleanup()

    def test_create_report_and_query_latest_report(self):
        async def run_test():
            payload = build_report_payload("edge1", "report-001")
            created = await self.main.create_report(self.main.EdgeReportIn(**payload))
            latest = await self.main.latest_edge_report("edge1")
            edges = await self.main.list_edges()

            self.assertEqual(created.status, "stored")
            self.assertEqual(created.edge_id, "edge1")
            self.assertEqual(latest.edge_id, "edge1")
            self.assertEqual(latest.report_id, "report-001")
            self.assertEqual(edges.edges[0].edge_id, "edge1")
            self.assertEqual(edges.edges[0].report_count, 1)

        import asyncio

        asyncio.run(run_test())

    def test_create_report_rejects_raw_payload_like_fields(self):
        payload = build_report_payload("edge1", "report-raw")
        payload["intel"]["context"]["payload_hex"] = "deadbeef"

        with self.assertRaises(ValueError):
            self.main.EdgeReportIn(**payload)

    def test_analyze_edge_and_network_use_llm_client_with_archived_reports(self):
        async def run_test():
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge1", "report-001"))
            )
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge2", "report-002"))
            )

            self.main.llm_client.analyze = AsyncMock(
                side_effect=[
                    {
                        "provider_response_id": "resp-edge",
                        "model": "mock-edge-model",
                        "analysis": {
                            "summary": "edge summary",
                            "findings": ["beaconing"],
                            "recommended_actions": ["investigate edge1"],
                            "confidence_notes": "high confidence",
                        },
                    },
                    {
                        "provider_response_id": "resp-network",
                        "model": "mock-network-model",
                        "analysis": {
                            "summary": "network summary",
                            "findings": ["cross-edge pattern"],
                            "recommended_actions": ["contain affected edges"],
                            "confidence_notes": "moderate confidence",
                        },
                    },
                ]
            )

            edge_analysis = await self.main.analyze_edge(
                "edge1",
                self.main.EdgeAnalyzeRequest(),
            )
            network_analysis = await self.main.analyze_network(
                self.main.NetworkAnalyzeRequest(),
            )

            self.assertEqual(edge_analysis.scope, "edge")
            self.assertEqual(edge_analysis.edge_id, "edge1")
            self.assertEqual(edge_analysis.analyzed_report_count, 1)
            self.assertEqual(network_analysis.scope, "network")
            self.assertEqual(sorted(network_analysis.edge_ids), ["edge1", "edge2"])
            self.assertEqual(network_analysis.analyzed_report_count, 2)
            self.assertEqual(self.main.llm_client.analyze.await_count, 2)

        import asyncio

        asyncio.run(run_test())

    def test_create_event_and_review_case_round_trip(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-100")
            self.main.llm_client.analyze = AsyncMock(
                return_value={
                    "provider_response_id": "resp-case",
                    "model": "mock-case-model",
                    "analysis": {
                        "final_label": "Botnet",
                        "confidence": 0.89,
                        "reason": "Edge label already matches available evidence.",
                    },
                }
            )

            created = await self.main.create_event(self.main.EventPackageIn(**payload))
            reviewed = await self.main.review_case(created.case_id)
            listed = await self.main.list_cases(limit=10)
            detail = await self.main.get_case(created.case_id)

            self.assertEqual(created.edge_id, "edge1")
            self.assertEqual(reviewed.case_id, created.case_id)
            self.assertEqual(reviewed.decision, "confirm")
            self.assertGreaterEqual(len(listed.cases), 1)
            self.assertEqual(detail.case_id, created.case_id)
            self.assertEqual(detail.review["decision"], "confirm")

        import asyncio

        asyncio.run(run_test())

    def test_review_case_correction_is_listed_in_corrections_endpoint(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-200", edge_label="Botnet")
            self.main.llm_client.analyze = AsyncMock(
                return_value={
                    "provider_response_id": "resp-case-correct",
                    "model": "mock-case-model",
                    "analysis": {
                        "final_label": "C2",
                        "confidence": 0.92,
                        "reason": "Cross-edge behavior matches C2 beaconing.",
                    },
                }
            )

            created = await self.main.create_event(self.main.EventPackageIn(**payload))
            reviewed = await self.main.review_case(created.case_id)
            corrections = await self.main.list_corrections(limit=10)

            self.assertEqual(reviewed.decision, "correct")
            self.assertEqual(corrections.records[0].case_id, created.case_id)
            self.assertEqual(corrections.records[0].central_label, "C2")

        import asyncio

        asyncio.run(run_test())

    def test_review_case_requests_more_context_with_action_dispatch_and_keeps_shape(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-300")
            payload["event"]["lightweight_evidence"] = {"key_tokens": ["dns"]}
            payload["event"]["retrieval_handle"]["supports_followup_tracking"] = True
            self.main.edge_client.request_context = AsyncMock(
                return_value={
                    "event_id": "event-300",
                    "evidence_id": "evidence-event-300",
                    "level": "summary_plus",
                    "payload": {"summary": {"packet_count": 8}},
                }
            )
            self.main.edge_client.dispatch_action = AsyncMock(
                return_value={
                    "status": "accepted",
                    "action_type": "increase_observation",
                    "case_id": "case-001",
                    "event_id": "event-300",
                    "tracking_ttl_seconds": 900,
                }
            )
            self.main.llm_client.analyze = AsyncMock()

            created = await self.main.create_event(self.main.EventPackageIn(**payload))
            reviewed = await self.main.review_case(created.case_id)
            detail = await self.main.get_case(created.case_id)

            self.assertEqual(reviewed.decision, "request_more_context")
            self.assertIsInstance(reviewed.context, dict)
            self.main.edge_client.request_context.assert_awaited_once()
            self.main.edge_client.dispatch_action.assert_awaited_once()
            self.assertEqual(detail.review["decision"], "request_more_context")
            self.assertEqual(detail.timeline[-1]["entry_type"], "edge_action_dispatched")
            self.main.llm_client.analyze.assert_not_awaited()

        import asyncio

        asyncio.run(run_test())

    def test_multi_edge_case_review_round_trip_preserves_case_scope(self):
        async def run_test():
            first = build_event_payload("edge1", "event-401")
            created = await self.main.create_event(self.main.EventPackageIn(**first))

            second = build_event_payload("edge2", "event-402")
            second["case_id"] = created.case_id
            second["event"]["lightweight_evidence"] = {
                "key_tokens": ["dns", "txt", "peer-edge"],
            }
            await self.main.create_event(self.main.EventPackageIn(**second))

            self.main.llm_client.analyze = AsyncMock(
                return_value={
                    "provider_response_id": "resp-case-multi-edge",
                    "model": "mock-case-model",
                    "analysis": {
                        "final_label": "Botnet",
                        "confidence": 0.91,
                        "reason": "Multi-edge evidence still supports the original label.",
                    },
                }
            )

            reviewed = await self.main.review_case(created.case_id)
            detail = await self.main.get_case(created.case_id)

            self.assertEqual(reviewed.decision, "confirm")
            self.assertEqual(sorted(detail.edge_ids), ["edge1", "edge2"])
            self.assertEqual(detail.correlation_summary["edge_count"], 2)
            self.assertEqual(detail.correlation_summary["event_count"], 2)
            self.assertEqual(detail.review["decision"], "confirm")

        import asyncio

        asyncio.run(run_test())

    def test_network_analyze_scopes_requested_edge_ids_only(self):
        async def run_test():
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge1", "report-401"))
            )
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge2", "report-402"))
            )
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge3", "report-403"))
            )

            self.main.llm_client.analyze = AsyncMock(
                return_value={
                    "provider_response_id": "resp-network-scope",
                    "model": "mock-network-model",
                    "analysis": {
                        "summary": "network summary",
                        "findings": ["cross-edge pattern"],
                        "recommended_actions": ["focus on edge1 and edge3"],
                        "confidence_notes": "moderate confidence",
                    },
                }
            )

            analysis = await self.main.analyze_network(
                self.main.NetworkAnalyzeRequest(edge_ids=["edge1", "edge3"], max_reports_per_edge=1)
            )

            self.assertEqual(analysis.scope, "network")
            self.assertEqual(analysis.edge_ids, ["edge1", "edge3"])
            self.assertEqual(analysis.analyzed_report_count, 2)

        import asyncio

        asyncio.run(run_test())
