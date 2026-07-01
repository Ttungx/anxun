import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

from fastapi.testclient import TestClient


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


def _adjudication_result(final_label, confidence, reason, *, model="mock-case-model", extra_trace=None):
    """Build an AgentResult that looks like the Runner produced a resolve_case
    tool call with the given verdict. The review adapter reads
    final_label/confidence/reason from that trace entry."""
    from app.llm_client import ChatResult  # noqa: F401  (kept for parity with chat-mock tests)
    from app.agent.result import AgentResult

    return AgentResult(
        intent="adjudicate",
        decision=None,
        final_label=None,
        confidence=None,
        reason=reason,
        reasoning_trace=[
            {
                "step": 1,
                "tool": "resolve_case",
                "arguments": {
                    "case_id": "ignored",
                    "final_label": final_label,
                    "confidence": confidence,
                    "reason": reason,
                },
                "finding": {"case_id": "ignored", "status": "resolved", "final_label": final_label},
            }
        ] + list(extra_trace or []),
        analysis={},
        context_budget_used=0,
        iterations=1,
        degraded=False,
        model=model,
        provider_response_id="resp-case",
    )


class CentralAgentApiTests(unittest.TestCase):
    def setUp(self):
        self._saved_db_path = os.environ.get("CENTRAL_AGENT_DB_PATH")
        self._saved_review_runtime = os.environ.get("CENTRAL_AGENT_REVIEW_RUNTIME")
        self._saved_checkpoint_db_path = os.environ.get("CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH")
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_RUNTIME", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH", None)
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
        os.environ.pop("CENTRAL_AGENT_REVIEW_RUNTIME", None)
        os.environ.pop("CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH", None)
        if self._saved_db_path is not None:
            os.environ["CENTRAL_AGENT_DB_PATH"] = self._saved_db_path
        if self._saved_review_runtime is not None:
            os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = self._saved_review_runtime
        if self._saved_checkpoint_db_path is not None:
            os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = self._saved_checkpoint_db_path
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

            from app.llm_client import ChatResult

            def _chat_result(resp_id, model, summary):
                # investigate intent asks the LLM for a JSON answer; the endpoint
                # parses result.reason via _parse_content, so embed JSON in content.
                content = (
                    '{"summary": "%s", "findings": [], "recommended_actions": [], '
                    '"confidence_notes": ""}' % summary
                )
                return ChatResult(
                    content=content, tool_calls=None, model=model,
                    provider_response_id=resp_id, raw_message={"role": "assistant"},
                )

            self.main.llm_client.chat = AsyncMock(
                side_effect=[
                    _chat_result("resp-edge", "mock-edge-model", "edge summary"),
                    _chat_result("resp-network", "mock-network-model", "network summary"),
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
            self.assertEqual(edge_analysis.analysis["summary"], "edge summary")
            self.assertEqual(network_analysis.scope, "network")
            self.assertEqual(sorted(network_analysis.edge_ids), ["edge1", "edge2"])
            self.assertEqual(network_analysis.analyzed_report_count, 2)
            self.assertEqual(network_analysis.analysis["summary"], "network summary")
            self.assertEqual(self.main.llm_client.chat.await_count, 2)

        import asyncio

        asyncio.run(run_test())

    def test_chat_rejects_when_external_llm_is_not_configured(self):
        # Force unconfigured state regardless of .env
        original_base = self.main.llm_client.base_url
        original_key = self.main.llm_client.api_key
        self.main.llm_client.base_url = ""
        self.main.llm_client.api_key = ""
        try:
            with TestClient(self.main.app) as client:
                response = client.post(
                    "/api/v1/chat",
                    json={"message": "What is happening?", "scope": "network"},
                )

            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["error_code"], "EXTERNAL_LLM_NOT_CONFIGURED")
        finally:
            self.main.llm_client.base_url = original_base
            self.main.llm_client.api_key = original_key

    def test_chat_requires_configured_external_llm(self):
        async def run_test():
            self.main.llm_client.base_url = ""
            self.main.llm_client.api_key = ""

            with self.assertRaises(self.main.HTTPException) as ctx:
                await self.main.chat(self.main.ChatRequest(message="What is happening?"))

            self.assertEqual(ctx.exception.status_code, 503)
            self.assertEqual(
                ctx.exception.detail.get("error_code"),
                "EXTERNAL_LLM_NOT_CONFIGURED",
            )

        import asyncio

        asyncio.run(run_test())

    def test_chat_uses_recent_reports_and_returns_summary_reply(self):
        async def run_test():
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge1", "report-chat-001"))
            )
            self.main.llm_client.base_url = "http://llm.example"
            self.main.llm_client.api_key = "test-key"
            from app.llm_client import ChatResult
            self.main.llm_client.chat = AsyncMock(
                return_value=ChatResult(
                    content="Edge1 shows beaconing; inspect the outbound callbacks.",
                    tool_calls=None,
                    model="mock-chat-model",
                    provider_response_id="resp-chat",
                    raw_message={"role": "assistant"},
                )
            )

            response = await self.main.chat(
                self.main.ChatRequest(
                    message="What should I inspect?",
                    scope="edge",
                    edge_id="edge1",
                )
            )

            self.assertEqual(
                response.reply,
                "Edge1 shows beaconing; inspect the outbound callbacks.",
            )
            self.assertRegex(response.message_id, r"^[0-9a-f-]{36}$")
            self.main.llm_client.chat.assert_awaited_once()
            # The endpoint forwards reports to the Runner via the payload, which
            # becomes the user message; assert the report reached the LLM.
            _, kwargs = self.main.llm_client.chat.await_args
            user_message = next(
                (m["content"] for m in kwargs["messages"] if m.get("role") == "user"),
                "",
            )
            self.assertIn("report-chat-001", user_message)
            self.assertIn("edge1", user_message)

        import asyncio

        asyncio.run(run_test())

    def test_chat_network_scope_uses_all_recent_reports(self):
        async def run_test():
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge1", "report-chat-network-001"))
            )
            await self.main.create_report(
                self.main.EdgeReportIn(**build_report_payload("edge2", "report-chat-network-002"))
            )
            self.main.llm_client.base_url = "http://llm.example"
            self.main.llm_client.api_key = "test-key"
            from app.llm_client import ChatResult
            self.main.llm_client.chat = AsyncMock(
                return_value=ChatResult(
                    content="Network scope includes edge1 and edge2.",
                    tool_calls=None,
                    model="mock-chat-model",
                    provider_response_id="resp-chat-network",
                    raw_message={"role": "assistant"},
                )
            )

            response = await self.main.chat(
                self.main.ChatRequest(
                    message="Summarize the network.",
                    scope="network",
                )
            )

            self.assertEqual(response.reply, "Network scope includes edge1 and edge2.")
            self.main.llm_client.chat.assert_awaited_once()
            _, kwargs = self.main.llm_client.chat.await_args
            user_message = next(
                (m["content"] for m in kwargs["messages"] if m.get("role") == "user"),
                "",
            )
            self.assertIn("report-chat-network-001", user_message)
            self.assertIn("report-chat-network-002", user_message)

        import asyncio

        asyncio.run(run_test())

    def test_create_event_and_review_case_round_trip(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-100")
            runner_mock = MagicMock()
            runner_mock.run = AsyncMock(return_value=_adjudication_result(
                "Botnet", 0.89, "Edge label already matches available evidence.",
            ))
            with patch("app.main.get_runner", return_value=runner_mock):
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

    def test_create_event_writes_assignment_decision_audit(self):
        """Task 4: ingest 路径自动写 assignment_decision timeline 审计条目。"""
        async def run_test():
            payload = build_event_payload("edge1", "event-audit-001")
            created = await self.main.create_event(self.main.EventPackageIn(**payload))
            case_id = created.case_id

            timeline = self.main.store.list_case_timeline(case_id, limit=50)
            decision_entries = [
                e for e in timeline if e["entry_type"] == "assignment_decision"
            ]
            self.assertEqual(len(decision_entries), 1)
            entry = decision_entries[0]
            self.assertEqual(entry["payload"]["event_id"], "event-audit-001")
            self.assertIn("decision", entry["payload"])
            self.assertIn("degraded", entry["payload"])
            self.assertIn("relations_written", entry["payload"])

        import asyncio

        asyncio.run(run_test())

    def test_create_event_attaches_related_event_to_existing_case(self):
        async def run_test():
            first = build_event_payload("edge1", "event-attach-001")
            first["event"]["identity"]["host_id"] = "host-shared-001"
            first_created = await self.main.create_event(self.main.EventPackageIn(**first))

            second = build_event_payload("edge2", "event-attach-002")
            second["event"]["identity"]["host_id"] = "host-shared-001"
            second_created = await self.main.create_event(self.main.EventPackageIn(**second))

            self.assertEqual(second_created.case_id, first_created.case_id)
            detail = await self.main.get_case(first_created.case_id)
            self.assertEqual(
                {event["event_id"] for event in detail.events},
                {"event-attach-001", "event-attach-002"},
            )
            self.assertEqual(sorted(detail.edge_ids), ["edge1", "edge2"])

            assignment_entries = [
                entry
                for entry in detail.timeline
                if entry["entry_type"] == "assignment_decision"
                and entry["payload"].get("event_id") == "event-attach-002"
            ]
            self.assertEqual(len(assignment_entries), 1)
            self.assertEqual(assignment_entries[0]["payload"]["decision"], "attach")

        import asyncio

        asyncio.run(run_test())

    def test_review_case_correction_is_listed_in_corrections_endpoint(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-200", edge_label="Botnet")
            runner_mock = MagicMock()
            runner_mock.run = AsyncMock(return_value=_adjudication_result(
                "C2", 0.92, "Cross-edge behavior matches C2 beaconing.",
                model="mock-case-model",
            ))

            with patch("app.main.get_runner", return_value=runner_mock):
                created = await self.main.create_event(self.main.EventPackageIn(**payload))
                reviewed = await self.main.review_case(created.case_id)
            corrections = await self.main.list_corrections(limit=10)

            self.assertEqual(reviewed.decision, "correct")
            self.assertEqual(corrections.records[0].case_id, created.case_id)
            self.assertEqual(corrections.records[0].central_label, "C2")

        import asyncio

        asyncio.run(run_test())

    def test_review_case_does_not_duplicate_runner_recorded_correction(self):
        async def run_test():
            payload = build_event_payload("edge1", "event-201", edge_label="Botnet")
            runner_mock = MagicMock()

            async def runner_side_effect(intent, payload, *, case_id):
                # review 路径现在传 CaseViewBundle（spec Task 3）。
                case_id = payload["case_header"]["case_id"]
                primary_event = self.main.store.list_case_events(case_id, limit=1)[0]
                case = self.main.store.get_case(case_id)
                analysis = {
                    "final_label": "C2",
                    "confidence": 0.92,
                    "reason": "Runner already recorded the correction.",
                    "model": "mock-case-model",
                }
                record = self.main._build_correction_record(case, primary_event, analysis)
                self.main.store.insert_correction(record)
                return _adjudication_result(
                    "C2",
                    0.92,
                    "Runner already recorded the correction.",
                    model="mock-case-model",
                    extra_trace=[
                        {
                            "step": 2,
                            "tool": "record_correction",
                            "arguments": {
                                "case_id": case_id,
                                "event_id": primary_event["event_id"],
                                "central_label": "C2",
                                "edge_label": "Botnet",
                                "reason": "Runner already recorded the correction.",
                            },
                            "finding": record,
                        }
                    ],
                )

            runner_mock.run = AsyncMock(side_effect=runner_side_effect)

            with patch("app.main.get_runner", return_value=runner_mock):
                created = await self.main.create_event(self.main.EventPackageIn(**payload))
                reviewed = await self.main.review_case(created.case_id)
            corrections = await self.main.list_corrections(limit=10)

            self.assertEqual(reviewed.decision, "correct")
            self.assertEqual(len(corrections.records), 1)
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

            runner_mock = MagicMock()
            runner_mock.run = AsyncMock(return_value=_adjudication_result(
                "Botnet", 0.91, "Multi-edge evidence still supports the original label.",
                model="mock-case-model",
            ))

            with patch("app.main.get_runner", return_value=runner_mock):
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

            from app.llm_client import ChatResult
            self.main.llm_client.chat = AsyncMock(
                return_value=ChatResult(
                    content='{"summary": "network summary", "findings": [], '
                    '"recommended_actions": [], "confidence_notes": ""}',
                    tool_calls=None,
                    model="mock-network-model",
                    provider_response_id="resp-network-scope",
                    raw_message={"role": "assistant"},
                )
            )

            analysis = await self.main.analyze_network(
                self.main.NetworkAnalyzeRequest(edge_ids=["edge1", "edge3"], max_reports_per_edge=1)
            )

            self.assertEqual(analysis.scope, "network")
            self.assertEqual(analysis.edge_ids, ["edge1", "edge3"])
            self.assertEqual(analysis.analyzed_report_count, 2)
            self.assertEqual(analysis.analysis["summary"], "network summary")

        import asyncio

        asyncio.run(run_test())

    def test_case_detail_surfaces_cross_edge_identity_and_ioc_signals(self):
        async def run_test():
            first = build_event_payload("edge1", "event-501")
            first["reported_at"] = "2026-04-14T10:00:00Z"
            first["event"]["identity"]["host_id"] = "workstation-7"
            first["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]
            created = await self.main.create_event(self.main.EventPackageIn(**first))

            second = build_event_payload("edge2", "event-502")
            second["case_id"] = created.case_id
            second["reported_at"] = "2026-04-14T10:04:00Z"
            second["event"]["identity"]["host_id"] = "workstation-7"
            second["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]
            await self.main.create_event(self.main.EventPackageIn(**second))

            detail = await self.main.get_case(created.case_id)
            summary = detail.correlation_summary
            signals = summary["cross_edge_signals"]
            signal_pairs = {
                (signal["signal_type"], signal["signal_value"])
                for signal in signals
            }
            signal_edges = {
                (signal["signal_type"], tuple(sorted(signal["edge_ids"])))
                for signal in signals
            }

            self.assertEqual(summary["cross_edge_signal_count"], 2)
            self.assertEqual(summary["time_window"]["window_seconds"], 240)
            self.assertEqual(
                signal_pairs,
                {
                    ("shared_identity", "host_id:workstation-7"),
                    ("shared_ioc", "dns:bad.example"),
                },
            )
            self.assertEqual(
                signal_edges,
                {
                    ("shared_identity", ("edge1", "edge2")),
                    ("shared_ioc", ("edge1", "edge2")),
                },
            )

        import asyncio

        asyncio.run(run_test())

    def test_review_case_response_exposes_correlation_snapshot(self):
        async def run_test():
            first = build_event_payload("edge1", "event-601")
            first["event"]["identity"]["host_id"] = "workstation-7"
            created = await self.main.create_event(self.main.EventPackageIn(**first))

            second = build_event_payload("edge2", "event-602")
            second["case_id"] = created.case_id
            second["event"]["identity"]["host_id"] = "workstation-7"
            await self.main.create_event(self.main.EventPackageIn(**second))

            runner_mock = MagicMock()
            runner_mock.run = AsyncMock(return_value=_adjudication_result(
                "Botnet", 0.94, "Shared host identity aligns across both edges.",
                model="mock-case-model",
            ))

            with patch("app.main.get_runner", return_value=runner_mock):
                reviewed = await self.main.review_case(created.case_id)
            detail = await self.main.get_case(created.case_id)

            self.assertEqual(reviewed.context["review_scope"], "cross_edge")
            self.assertEqual(reviewed.context["signal_count"], 1)
            self.assertEqual(detail.review["review_scope"], "cross_edge")
            self.assertEqual(detail.review["signal_count"], 1)

        import asyncio

        asyncio.run(run_test())

    def test_review_case_runner_runtime_preserves_response_contract(self):
        async def run_test():
            # The runtime-switch layer is gone (LangGraph removed). /review now
            # delegates Branch C to CentralAgentRunner; this test pins the
            # CaseReviewResponse + case_reviewed timeline contract that the
            # Runner-backed path must still satisfy.
            payload = build_event_payload("edge1", "event-911")
            created = await self.main.create_event(self.main.EventPackageIn(**payload))

            runner_mock = MagicMock()
            runner_mock.run = AsyncMock(return_value=_adjudication_result(
                "Botnet", 0.89, "Edge label already matches available evidence.",
                model="mock-case-model",
            ))

            with patch("app.main.get_runner", return_value=runner_mock):
                reviewed = await self.main.review_case(created.case_id)
            detail = await self.main.get_case(created.case_id)

            expected_response_fields = {
                "case_id",
                "decision",
                "final_label",
                "final_confidence",
                "reason",
                "context",
            }
            self.assertEqual(set(reviewed.model_dump().keys()), expected_response_fields)
            self.assertEqual(reviewed.case_id, created.case_id)
            self.assertEqual(reviewed.decision, "confirm")
            self.assertEqual(reviewed.final_label, "Botnet")
            self.assertAlmostEqual(reviewed.final_confidence, 0.89, places=6)
            self.assertEqual(reviewed.reason, "Edge label already matches available evidence.")
            self.assertIsInstance(reviewed.context, dict)
            self.assertEqual(
                reviewed.context,
                {
                    "review_scope": "single_edge",
                    "correlated_edge_ids": ["edge1"],
                    "signal_count": 0,
                    "top_signals": [],
                },
            )

            self.assertEqual(
                detail.review,
                {
                    "decision": "confirm",
                    "final_label": "Botnet",
                    "final_confidence": 0.89,
                    "resolution_reason": reviewed.reason,
                    **reviewed.context,
                },
            )
            self.assertEqual(detail.timeline[-1].get("entry_type"), "case_reviewed")
            timeline_payload = detail.timeline[-1]["payload"]
            self.assertEqual(timeline_payload.get("decision"), "confirm")
            self.assertEqual(timeline_payload.get("final_label"), "Botnet")
            self.assertAlmostEqual(timeline_payload.get("final_confidence"), 0.89, places=6)
            self.assertEqual(timeline_payload.get("resolution_reason"), reviewed.reason)

        import asyncio

        asyncio.run(run_test())

    def test_review_case_rejects_removed_runtime_override_without_env_wording(self):
        async def run_test():
            with self.assertRaises(self.main.HTTPException) as ctx:
                await self.main.review_case("case-001", runtime="langgraph")

            self.assertEqual(ctx.exception.status_code, 400)
            self.assertEqual(ctx.exception.detail.get("error_code"), "REVIEW_RUNTIME_UNSUPPORTED")
            message = ctx.exception.detail.get("message", "")
            self.assertIn("review runtime override", message)
            self.assertNotIn("CENTRAL_AGENT_REVIEW_RUNTIME", message)

        import asyncio

        asyncio.run(run_test())

    def test_review_case_request_more_context_preserves_edge_action_timeline_contract(self):
        async def run_test():
            def request_more_context_payload(event_id: str) -> dict:
                payload = build_event_payload("edge1", event_id)
                payload["event"]["lightweight_evidence"] = {"key_tokens": ["dns"]}
                payload["event"]["retrieval_handle"]["supports_followup_tracking"] = True
                return payload

            event_id = "event-912"
            self.main.edge_client.request_context = AsyncMock(
                return_value={
                    "event_id": event_id,
                    "evidence_id": f"evidence-{event_id}",
                    "level": "summary_plus",
                    "payload": {"summary": {"packet_count": 8}},
                }
            )
            self.main.edge_client.dispatch_action = AsyncMock(
                return_value={
                    "status": "accepted",
                    "action_type": "increase_observation",
                    "case_id": "case-001",
                    "event_id": event_id,
                    "tracking_ttl_seconds": 900,
                }
            )
            self.main.llm_client.analyze = AsyncMock()

            created = await self.main.create_event(
                self.main.EventPackageIn(**request_more_context_payload(event_id))
            )
            reviewed = await self.main.review_case(created.case_id)
            detail = await self.main.get_case(created.case_id)
            context_payload = detail.timeline[-2]["payload"]
            action_payload = detail.timeline[-1]["payload"]

            self.assertEqual(reviewed.decision, "request_more_context")
            self.assertEqual(
                reviewed.context,
                {
                    "event_id": event_id,
                    "evidence_id": f"evidence-{event_id}",
                    "level": "summary_plus",
                    "payload": {"summary": {"packet_count": 8}},
                },
            )
            self.assertEqual(detail.timeline[-2]["entry_type"], "context_requested")
            self.assertEqual(detail.timeline[-1]["entry_type"], "edge_action_dispatched")
            self.assertEqual(context_payload["reason"], "edge_signal_low")
            self.assertEqual(context_payload["edge_id"], "edge1")
            self.assertEqual(context_payload["event_id"], event_id)
            self.assertEqual(context_payload["evidence_id"], f"evidence-{event_id}")
            self.assertEqual(context_payload["level"], "summary_plus")
            self.assertEqual(context_payload["response"], reviewed.context)
            self.assertEqual(
                detail.review,
                {
                    "decision": "request_more_context",
                    **context_payload,
                },
            )
            self.assertEqual(action_payload["action_type"], "increase_observation")
            self.assertEqual(action_payload["edge_id"], "edge1")
            self.assertEqual(action_payload["event_id"], event_id)
            self.assertEqual(
                action_payload["response"]["action_type"],
                "increase_observation",
            )
            self.assertEqual(
                action_payload["response"]["event_id"],
                event_id,
            )
            self.main.llm_client.analyze.assert_not_awaited()

        import asyncio

        asyncio.run(run_test())
