import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import types

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

if "loguru" not in sys.modules:
    class _DummyLogger:
        def remove(self):
            return None

        def add(self, *args, **kwargs):
            return None

        def bind(self, **kwargs):
            return self

        def info(self, *args, **kwargs):
            return None

        def error(self, *args, **kwargs):
            return None

        def exception(self, *args, **kwargs):
            return None

    sys.modules["loguru"] = types.SimpleNamespace(logger=_DummyLogger())

if "app.flow_processor" not in sys.modules:
    sys.modules["app.flow_processor"] = types.SimpleNamespace(
        FlowProcessor=type("FlowProcessor", (), {}),
        Flow=type("Flow", (), {}),
    )

if "app.traffic_tokenizer" not in sys.modules:
    sys.modules["app.traffic_tokenizer"] = types.SimpleNamespace(
        TrafficTokenizer=type("TrafficTokenizer", (), {})
    )

from app import main


class PipelineReportingTests(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        main.tasks.clear()
        if hasattr(main, "evidence_cache"):
            main.evidence_cache.clear()

    async def test_attach_central_reporting_skips_when_result_missing(self):
        task = main.Task(task_id="task-empty")

        status = await main.attach_central_reporting(task)

        self.assertEqual(status, {"status": "skipped", "message": "task.result is empty"})

    async def test_zero_flow_pipeline_stores_central_reporting_status(self):
        task = main.Task(task_id="task-zero", pcap_path="/tmp/fake.pcap", pcap_size=128)
        main.tasks[task.task_id] = task

        reporter_mock = AsyncMock(
            return_value={
                "status": "stored",
                "event_id": "event-task-zero",
                "case_id": "case-task-zero",
            }
        )
        flow_processor = SimpleNamespace(process_pcap=lambda _: ([], {"total_packets": 4}))
        tokenizer = SimpleNamespace()

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main.central_reporter, "report_event", reporter_mock):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.COMPLETED)
        self.assertEqual(task.stage, main.TaskStage.COMPLETED)
        self.assertEqual(task.result["meta"]["central_reporting"]["status"], "stored")
        self.assertEqual(task.result["meta"]["central_reporting"]["case_id"], "case-task-zero")
        self.assertEqual(task.result["meta"]["central_reporting"]["event_id"], "event-task-zero")
        ledger_meta = task.result["meta"]["observation_ledger"]
        self.assertEqual(ledger_meta["observed"], 0)
        self.assertTrue(ledger_meta["conservation"])
        self.assertEqual(ledger_meta["counts"]["svm_negative"], 0)
        baseline_without_reporting = {
            "meta": {
                key: value
                for key, value in task.result["meta"].items()
                if key != "central_reporting"
            },
            "statistics": dict(task.result["statistics"]),
            "threats": list(task.result["threats"]),
            "metrics": dict(task.result["metrics"]),
        }
        baseline_without_reporting["metrics"]["json_output_size_bytes"] = 0
        baseline_size = len(main.json.dumps(baseline_without_reporting).encode("utf-8"))
        self.assertGreater(task.result["metrics"]["json_output_size_bytes"], baseline_size)
        self.assertEqual(
            task.result["metrics"]["json_output_size_bytes"],
            len(main.json.dumps(task.result).encode("utf-8")),
        )

    async def test_failed_central_reporting_is_recorded_without_failing_pipeline(self):
        task = main.Task(task_id="task-normal", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow = SimpleNamespace(
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "8.8.8.8",
                    "src_port": 50123,
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            ),
            start_time=1712655000,
            end_time=1712655060,
            packet_count=5,
            total_bytes=2500,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow], {"total_packets": 5}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda _: "flow text",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 12, False),
            parse_llm_response=lambda _: {
                "primary_label": "Botnet",
                "secondary_label": "C2 Beaconing",
            },
        )
        reporter_mock = AsyncMock(
            return_value={
                "status": "failed",
                "error_code": "CENTRAL_EVENT_UPLOAD_FAILED",
                "message": "central down",
            }
        )
        model_client = SimpleNamespace(classify=AsyncMock(return_value="Botnet"))

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main, "call_svm_service", AsyncMock(return_value={"prediction": 1, "confidence": 0.88})), patch.object(
            main, "build_classification_model_client", return_value=model_client
        ), patch.object(main.central_reporter, "report_event", reporter_mock):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.COMPLETED)
        self.assertEqual(task.stage, main.TaskStage.COMPLETED)
        self.assertEqual(task.progress, 100)
        self.assertEqual(task.result["meta"]["central_reporting"]["status"], "failed")
        self.assertEqual(
            task.result["meta"]["central_reporting"]["error_code"],
            "CENTRAL_EVENT_UPLOAD_FAILED",
        )

    async def test_reporting_exception_is_recorded_without_failing_pipeline(self):
        task = main.Task(task_id="task-exception", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow = SimpleNamespace(
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "8.8.8.8",
                    "src_port": 50123,
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            ),
            start_time=1712655000,
            end_time=1712655060,
            packet_count=5,
            total_bytes=2500,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow], {"total_packets": 5}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda _: "flow text",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 12, False),
            parse_llm_response=lambda _: {
                "primary_label": "Botnet",
                "secondary_label": "C2 Beaconing",
            },
        )
        model_client = SimpleNamespace(classify=AsyncMock(return_value="Botnet"))

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main, "call_svm_service", AsyncMock(return_value={"prediction": 1, "confidence": 0.88})), patch.object(
            main, "build_classification_model_client", return_value=model_client
        ), patch.object(main.central_reporter, "report_event", AsyncMock(side_effect=RuntimeError("boom"))):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.COMPLETED)
        self.assertEqual(task.stage, main.TaskStage.COMPLETED)

    async def test_status_payload_includes_stage_progress_and_counters(self):
        task = main.Task(task_id="task-progress")
        task.status = "active"
        task.stage = "svm_prefilter"
        task.progress = 31
        task.overall_progress = 31
        task.stage_progress = 12
        task.stage_counters = {"processed": 120, "total": 950}
        task.last_progress_at = "2026-04-20T14:21:00Z"
        main.tasks[task.task_id] = task

        payload = await main.get_task_status(task.task_id)

        self.assertEqual(payload["status"], "active")
        self.assertEqual(payload["stage"], "svm_prefilter")
        self.assertEqual(payload["overall_progress"], 31)
        self.assertEqual(payload["stage_progress"], 12)
        self.assertEqual(payload["stage_counters"]["processed"], 120)
        self.assertEqual(payload["last_progress_at"], "2026-04-20T14:21:00Z")

    async def test_streaming_svm_prefilter_progress_uses_stable_candidate_denominator(self):
        task = main.Task(task_id="task-streaming-svm", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        task.status = "active"
        task.stage = main.TaskStage.SVM_PREFILTER
        task.progress = 44
        task.overall_progress = 44
        task.stage_progress = 38
        task.stage_counters = {
            "evaluated": 3,
            "prefilter_ready": 5,
            "total_candidates": 11,
        }
        task.last_progress_at = "2026-04-20T14:22:00Z"
        task.replay_cursor = {
            "packets_ingested": 380,
            "total_packets": 1000,
        }

        payload = await main.get_task_status(task.task_id)

        self.assertEqual(payload["stage"], "svm_prefilter")
        self.assertEqual(payload["stage_progress"], 38)
        self.assertEqual(
            payload["stage_counters"],
            {
                "evaluated": 3,
                "prefilter_ready": 5,
                "total_candidates": 11,
            },
        )
        self.assertEqual(
            payload["replay_cursor"],
            {
                "packets_ingested": 380,
                "total_packets": 1000,
            },
        )

    async def test_active_task_summary_exposes_recoverable_runtime_snapshot(self):
        task = main.Task(task_id="task-runtime", pcap_path="/tmp/fake.pcap", pcap_size=128)
        task.status = "active"
        task.stage = main.TaskStage.PACKET_INTAKE
        task.overall_progress = 14
        task.stage_progress = 55
        task.stage_counters = {"packets_ingested": 140, "total_packets": 1000}
        task.last_progress_at = "2026-04-20T15:00:00Z"
        main.tasks[task.task_id] = task

        payload = await main.get_active_tasks()

        self.assertEqual(payload[0]["task_id"], "task-runtime")
        self.assertEqual(payload[0]["overall_progress"], 14)
        self.assertTrue(payload[0]["recoverable"])

    async def test_pipeline_sets_real_stage_names_before_completion(self):
        task = main.Task(task_id="task-stage-contract", pcap_path="/tmp/fake.pcap", pcap_size=128)
        main.tasks[task.task_id] = task

        flow_processor = SimpleNamespace(process_pcap=lambda _: ([], {"total_packets": 0}))
        tokenizer = SimpleNamespace()

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ):
            await main.run_detection_pipeline(task.task_id)

        self.assertIn(task.status, {"active", "completed"})
        self.assertEqual(task.stage, main.TaskStage.COMPLETED)
        self.assertGreaterEqual(task.overall_progress, 0)

    async def test_pipeline_refreshes_deep_analysis_progress_after_each_completed_window(self):
        task = main.Task(task_id="task-deep-analysis-heartbeat", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow_one = SimpleNamespace(
            src="10.0.0.1",
            sport=1111,
            dst="10.0.0.2",
            dport=443,
            proto="TCP",
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.1",
                    "src_port": 1111,
                    "dst_ip": "10.0.0.2",
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            ),
            packet_count=5,
            total_bytes=2500,
            start_time=1.0,
            end_time=1.5,
        )
        flow_two = SimpleNamespace(
            src="10.0.0.3",
            sport=2222,
            dst="10.0.0.4",
            dport=8443,
            proto="TCP",
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.3",
                    "src_port": 2222,
                    "dst_ip": "10.0.0.4",
                    "dst_port": 8443,
                    "protocol": "TCP",
                }
            ),
            packet_count=6,
            total_bytes=3600,
            start_time=2.0,
            end_time=2.5,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow_one, flow_two], {"total_packets": 11}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda flow: f"flow text {flow.sport}",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 12, False),
            parse_llm_response=lambda _: {"final_label": "Botnet", "secondary_label": "C2", "llm_confidence": 0.93},
        )
        model_client = SimpleNamespace(classify=AsyncMock(side_effect=["Botnet", "Botnet"]))

        deep_updates = []
        real_update = main.update_task_progress

        def spying_update(task_obj, **kwargs):
            if kwargs["stage"] == main.TaskStage.DEEP_ANALYSIS:
                deep_updates.append(dict(kwargs["counters"]))
            return real_update(task_obj, **kwargs)

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main, "call_svm_service", AsyncMock(return_value={"prediction": 1, "confidence": 0.91})), patch.object(
            main, "build_classification_model_client", return_value=model_client
        ), patch.object(main, "update_task_progress", side_effect=spying_update):
            await main.run_detection_pipeline(task.task_id)

        self.assertGreaterEqual(len(deep_updates), 3)
        self.assertEqual(deep_updates[0]["completed"], 0)
        self.assertIn(1, [update["completed"] for update in deep_updates])
        self.assertEqual(deep_updates[-1]["completed"], 2)

    async def test_pipeline_does_not_count_normal_llm_verdict_as_threat(self):
        task = main.Task(task_id="task-normal-verdict", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow = SimpleNamespace(
            src="10.0.0.1",
            sport=50123,
            dst="8.8.8.8",
            dport=443,
            proto="TCP",
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.1",
                    "src_port": 50123,
                    "dst_ip": "8.8.8.8",
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            ),
            packet_count=5,
            total_bytes=2500,
            start_time=1.0,
            end_time=1.5,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow], {"total_packets": 5}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda _: "benign gmail flow",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 12, False),
            parse_llm_response=lambda _: {
                "primary_label": "Normal",
                "final_label": "Normal",
                "llm_raw_label": "Normal",
                "llm_confidence": 0.98,
                "final_reason": "benign application traffic",
                "guardrail_candidate": True,
                "evidence_signals": [],
            },
        )
        model_client = SimpleNamespace(classify=AsyncMock(return_value='{"label":"Normal"}'))

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main, "call_svm_service", AsyncMock(return_value={"prediction": 1, "confidence": 0.91})), patch.object(
            main, "build_classification_model_client", return_value=model_client
        ):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.COMPLETED)
        self.assertEqual(task.result["threats"], [])
        self.assertEqual(task.result["incidents"], [])
        self.assertEqual(task.result["statistics"]["anomaly_flows_detected"], 0)
        self.assertEqual(task.result["statistics"]["llm_windows_analyzed"], 1)
        self.assertEqual(task.result["statistics"]["llm_normal_windows"], 1)

    async def test_pipeline_marks_task_failed_without_reraising_service_http_exception(self):
        task = main.Task(task_id="task-http-failure", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow = SimpleNamespace(
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "8.8.8.8",
                    "src_port": 50123,
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            ),
            start_time=1712655000,
            end_time=1712655060,
            packet_count=5,
            total_bytes=2500,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow], {"total_packets": 5}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda _: "flow text",
        )
        tokenizer = SimpleNamespace()

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(
            main,
            "call_svm_service",
            AsyncMock(
                side_effect=main.HTTPException(
                    status_code=503,
                    detail={
                        "error_code": "SVM_SERVICE_UNAVAILABLE",
                        "message": "SVM service timeout",
                    },
                )
            ),
        ):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.FAILED)
        self.assertEqual(task.stage, main.TaskStage.FAILED)
        self.assertEqual(task.progress, 0)
        self.assertTrue(task.error)
        # FND-01: provider failure is observed without changing task-failed semantics.
        failures = getattr(task, "provider_failures", None) or []
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["provider"], "svm-filter-service")
        self.assertEqual(failures[0]["error_code"], "SVM_SERVICE_UNAVAILABLE")
        self.assertIn("queued", failures[0]["queue_snapshot"])

    async def test_pipeline_analyzes_only_pending_low_confidence_windows(self):
        """Low-confidence windows must not silently complete without deep analysis."""
        task = main.Task(task_id="task-only-pending", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow = SimpleNamespace(
            five_tuple=SimpleNamespace(
                to_dict=lambda: {
                    "src_ip": "10.0.0.9",
                    "dst_ip": "1.1.1.1",
                    "src_port": 4444,
                    "dst_port": 53,
                    "protocol": "UDP",
                }
            ),
            start_time=1712655000,
            end_time=1712655060,
            packet_count=4,
            total_bytes=800,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow], {"total_packets": 4}),
            extract_unified_features=lambda _: {"feature": 1},
            flow_to_text=lambda _: "low confidence dns flow",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 8, False),
            parse_llm_response=lambda _: {
                "primary_label": "Botnet",
                "final_label": "Botnet",
                "llm_raw_label": "Botnet",
                "llm_confidence": 0.7,
                "final_reason": "suspicious dns",
                "guardrail_candidate": False,
                "evidence_signals": [],
            },
        )
        model_client = SimpleNamespace(classify=AsyncMock(return_value='{"label":"Botnet"}'))

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(
            main,
            "call_svm_service",
            AsyncMock(
                return_value={
                    "prediction": 1,
                    "confidence": 0.40,
                    "boundary_recall": True,
                }
            ),
        ), patch.object(main, "build_classification_model_client", return_value=model_client), patch.object(
            main.central_reporter, "report_event", AsyncMock(return_value={"status": "skipped"})
        ), patch.object(
            main.central_reporter, "report", AsyncMock(return_value={"status": "skipped"})
        ):
            await main.run_detection_pipeline(task.task_id)

        self.assertEqual(task.status, main.TaskStage.COMPLETED)
        self.assertEqual(task.result["statistics"]["llm_windows_analyzed"], 1)
        self.assertEqual(task.result["statistics"]["boundary_recalled_flows"], 1)
        self.assertEqual(task.result["statistics"]["svm_positive_flows"], 1)
        conservation = task.result["statistics"]["window_conservation"]
        self.assertEqual(conservation["submitted"], conservation["analyzed"] + conservation["failed"])
        self.assertEqual(len(task.result["threats"]), 1)
        self.assertEqual(task.result["threats"][0]["flow_metadata"]["boundary_recall"], "true")

    async def test_edge_context_endpoint_returns_correlated_flows(self):
        main.evidence_cache.put(
            event_id="event-001",
            evidence_id="evidence-001",
            summary={"headline": "beaconing"},
            evidence={"tokens": ["dns"]},
            correlated_flows=[{"flow_id": "flow-002"}],
        )

        response = await main.get_event_context("event-001", "correlated_flows", "evidence-001")
        self.assertEqual(response["level"], "correlated_flows")
        self.assertEqual(response["payload"]["correlated_flows"][0]["flow_id"], "flow-002")

    async def test_canonical_context_endpoint_returns_cached_evidence(self):
        main.evidence_cache.put(
            event_id="event-001",
            evidence_id="evidence-001",
            summary={"headline": "beaconing"},
            evidence={"tokens": ["dns"]},
            correlated_flows=[{"flow_id": "flow-002"}],
        )

        response = await main.get_context_by_evidence_id(
            "evidence-001",
            event_id="event-001",
            level="summary_plus",
        )

        self.assertEqual(response["event_id"], "event-001")
        self.assertEqual(response["evidence_id"], "evidence-001")
        self.assertEqual(response["level"], "summary_plus")
        self.assertEqual(response["payload"]["summary"]["headline"], "beaconing")

    async def test_execute_action_endpoint_accepts_supported_actions(self):
        response = await main.execute_action({"action_type": "increase_observation"})
        self.assertEqual(response["status"], "accepted")
        self.assertEqual(response["action_type"], "increase_observation")

        response = await main.execute_action(
            {"action_type": "track_entity", "entity": {"ip": "10.0.0.5"}}
        )
        self.assertEqual(response["status"], "accepted")
        self.assertEqual(response["action_type"], "track_entity")
        self.assertEqual(response["tracked_entity"], {"ip": "10.0.0.5"})

    async def test_execute_action_endpoint_updates_observation_policy(self):
        response = await main.execute_action(
            {
                "action_type": "track_entity",
                "case_id": "case-001",
                "event_id": "event-001",
                "entity": "10.0.0.5",
                "tracking_ttl_seconds": 60,
            }
        )

        self.assertEqual(response["status"], "accepted")
        self.assertTrue(
            main.observation_policy.should_track_flow(
                ("10.0.0.5", 50123, "8.8.8.8", 443, "TCP")
            )
        )

    async def test_execute_action_endpoint_rejects_unsupported_action(self):
        with self.assertRaises(main.HTTPException) as ctx:
            await main.execute_action({"action_type": "unsupported"})
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_attach_central_reporting_uses_runtime_cache_ttl_in_event_package(self):
        task = main.Task(task_id="task-ttl", pcap_size=256)
        task.result = {
            "meta": {"timestamp": "2026-04-12T10:00:00Z"},
            "statistics": {},
            "threats": [{"id": "threat-001", "classification": {"primary_label": "Botnet"}}],
            "metrics": {"json_output_size_bytes": 0},
        }
        reporter_mock = AsyncMock(return_value={"status": "stored"})
        original_ttl = main.evidence_cache.default_ttl_seconds
        main.evidence_cache.default_ttl_seconds = 321

        try:
            with patch.object(main.central_reporter, "report_event", reporter_mock):
                await main.attach_central_reporting(task)
        finally:
            main.evidence_cache.default_ttl_seconds = original_ttl

        payload = reporter_mock.await_args.args[0]
        self.assertEqual(payload["event"]["retrieval_handle"]["cache_ttl_seconds"], 321)

    async def test_attach_central_reporting_uploads_report_and_event_payloads(self):
        task = main.Task(task_id="task-reporting", pcap_size=256)
        task.result = {
            "meta": {
                "task_id": "task-reporting",
                "timestamp": "2026-04-12T10:00:00Z",
                "agent_version": "edge-agent-v1",
            },
            "statistics": {"anomaly_flows_detected": 1},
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
                        "confidence": 0.91,
                        "model": "Qwen3.5-0.8B",
                    },
                    "flow_metadata": {"packet_count": 5, "byte_count": 2500},
                    "token_info": {"token_count": 12, "truncated": False},
                }
            ],
            "metrics": {"json_output_size_bytes": 0},
        }
        report_mock = AsyncMock(
            return_value={
                "status": "stored",
                "report_id": "task-reporting",
                "edge_id": main.EDGE_ID,
            }
        )
        event_mock = AsyncMock(
            return_value={
                "status": "stored",
                "event_id": "event-task-reporting",
                "case_id": "case-task-reporting",
                "edge_id": main.EDGE_ID,
            }
        )

        with patch.object(main.central_reporter, "report", report_mock), patch.object(
            main.central_reporter, "report_event", event_mock
        ):
            status = await main.attach_central_reporting(task)

        self.assertEqual(status["status"], "stored")
        self.assertEqual(status["case_id"], "case-task-reporting")
        self.assertEqual(status["report_status"]["status"], "stored")
        report_payload = report_mock.await_args.args[0]
        event_payload = event_mock.await_args.args[0]
        self.assertEqual(report_payload["edge_id"], main.EDGE_ID)
        self.assertEqual(report_payload["report_id"], "task-reporting")
        self.assertEqual(event_payload["edge_id"], main.EDGE_ID)
        self.assertEqual(event_payload["event_id"], "event-task-reporting")

    async def test_attach_central_reporting_handles_malformed_first_threat(self):
        task = main.Task(task_id="task-malformed", pcap_size=256)
        task.result = {
            "meta": {"timestamp": "2026-04-12T10:00:00Z"},
            "statistics": {},
            "threats": ["bad-threat", {"id": "threat-002"}],
            "metrics": {"json_output_size_bytes": 0},
        }
        reporter_mock = AsyncMock(return_value={"status": "stored"})

        with patch.object(main.central_reporter, "report_event", reporter_mock):
            status = await main.attach_central_reporting(task)

        self.assertEqual(status["status"], "stored")
        payload = reporter_mock.await_args.args[0]
        self.assertEqual(payload["flow_id"], "flow-task-malformed")

    async def test_edge_context_endpoint_rejects_invalid_level(self):
        with self.assertRaises(main.HTTPException) as ctx:
            await main.get_event_context("event-001", "invalid", "evidence-001")
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_edge_context_endpoint_returns_404_for_missing_evidence(self):
        with self.assertRaises(main.HTTPException) as ctx:
            await main.get_event_context("event-404", "summary_plus", "evidence-404")
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
