import sys
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


CENTRAL_DIR = Path(__file__).resolve().parents[1]
EDGE_DIR = CENTRAL_DIR.parents[0] / "edge-agent"
CENTRAL_APP_DIR = CENTRAL_DIR / "app"
DOCS_DIR = CENTRAL_DIR.parents[1] / "docs"
LOADED_PACKAGE_ALIASES: set[str] = set()


def read_docs(*relative_paths: str) -> str:
    return "\n".join((DOCS_DIR / path).read_text(encoding="utf-8") for path in relative_paths)


def load_package_module(package_name: str, package_dir: Path, module_name: str):
    if package_name not in sys.modules:
        package_spec = spec_from_file_location(
            package_name,
            package_dir / "__init__.py",
            submodule_search_locations=[str(package_dir)],
        )
        assert package_spec and package_spec.loader
        package = module_from_spec(package_spec)
        sys.modules[package_name] = package
        LOADED_PACKAGE_ALIASES.add(package_name)
        package_spec.loader.exec_module(package)

    full_name = f"{package_name}.{module_name}"
    if full_name in sys.modules:
        return sys.modules[full_name]

    module_spec = spec_from_file_location(full_name, package_dir / f"{module_name}.py")
    assert module_spec and module_spec.loader
    module = module_from_spec(module_spec)
    sys.modules[full_name] = module
    LOADED_PACKAGE_ALIASES.add(full_name)
    module_spec.loader.exec_module(module)
    return module


EDGE_REPORT_MAPPER = EDGE_DIR / "app" / "report_mapper.py"
SPEC = spec_from_file_location("edge_report_mapper", EDGE_REPORT_MAPPER)
assert SPEC and SPEC.loader
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
build_edge_report_payload = MODULE.build_edge_report_payload

central_models = load_package_module("central_contract_app", CENTRAL_APP_DIR, "models")
central_security = load_package_module("central_contract_app", CENTRAL_APP_DIR, "security")
central_main = load_package_module("central_contract_app", CENTRAL_APP_DIR, "main")
edge_observation = load_package_module(
    "edge_contract_app",
    EDGE_DIR / "app",
    "observation_policy",
)
EdgeReportIn = central_models.EdgeReportIn
EventPackageIn = central_models.EventPackageIn
CorrectionRecord = central_models.CorrectionRecord
CaseReviewResponse = central_main.CaseReviewResponse
CaseDetailResponse = central_main.CaseDetailResponse
DENIED_INTEL_FIELDS = central_security.DENIED_INTEL_FIELDS


def build_edge_result() -> dict:
    return {
        "meta": {
            "task_id": "task-contract-001",
            "timestamp": "2026-04-10T10:00:00+00:00",
            "agent_version": "edge-agent-v1",
            "processing_time_ms": 980,
        },
        "statistics": {
            "total_packets": 64,
            "total_flows": 6,
            "normal_flows_dropped": 5,
            "anomaly_flows_detected": 1,
            "svm_filter_rate": "83.3%",
            "bandwidth_reduction": "78.5%",
        },
        "threats": [
            {
                "id": "threat-contract-001",
                "five_tuple": {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "8.8.8.8",
                    "src_port": 50123,
                    "dst_port": 443,
                    "protocol": "TCP",
                },
                "classification": {
                    "primary_label": "Botnet",
                    "secondary_label": "Beaconing",
                    "confidence": 0.93,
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
            "json_output_size_bytes": 880,
            "bandwidth_saved_percent": 78.5,
        },
    }


def build_payload() -> dict:
    return build_edge_report_payload(
        result=build_edge_result(),
        edge_id="edge1",
        max_time_window=60,
        max_packet_count=10,
        max_token_length=690,
    )


def build_event_package_payload() -> dict:
    return {
        "edge_id": "edge1",
        "event_id": "event-contract-001",
        "flow_id": "flow-contract-001",
        "session_id": "session-contract-001",
        "source": "edge-agent",
        "reported_at": "2026-04-12T10:00:00+00:00",
        "event": {
            "identity": {
                "event_id": "event-contract-001",
                "edge_id": "edge1",
                "flow_id": "flow-contract-001",
                "session_id": "session-contract-001",
            },
            "flow_summary": {"packet_count": 8, "byte_count": 4120},
            "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.93},
            "lightweight_evidence": {"key_tokens": ["dns", "txt"]},
            "local_context": {"similar_event_count": 1},
            "retrieval_handle": {
                "evidence_id": "evidence-contract-001",
                "available_levels": ["summary_plus"],
            },
        },
    }


class ContractGovernanceTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        for module_name in sorted(LOADED_PACKAGE_ALIASES, reverse=True):
            sys.modules.pop(module_name, None)
        LOADED_PACKAGE_ALIASES.clear()

    def test_case_review_response_contract_fields_are_runtime_invariant(self):
        # The runtime is an implementation detail; the API response contract must remain stable.
        self.assertEqual(
            set(CaseReviewResponse.model_fields.keys()),
            {
                "case_id",
                "decision",
                "final_label",
                "final_confidence",
                "reason",
                "context",
            },
        )

    def test_case_detail_response_exposes_timeline_and_review_contract(self):
        self.assertIn("timeline", CaseDetailResponse.model_fields)
        self.assertIn("review", CaseDetailResponse.model_fields)
        self.assertIn("resolution_reason", CaseDetailResponse.model_fields)

    def test_edge_report_mapper_output_preserves_expected_contract_shape(self):
        payload = build_payload()

        self.assertEqual(payload["edge_id"], "edge1")
        self.assertEqual(payload["report_id"], "task-contract-001")
        self.assertEqual(payload["source"], "edge-agent")
        self.assertEqual(payload["reported_at"], "2026-04-10T10:00:00+00:00")
        self.assertEqual(payload["intel"]["schema_version"], "edge-intel/v1")
        self.assertEqual(payload["intel"]["summary"]["threat_count"], 1)
        self.assertEqual(payload["intel"]["summary"]["risk_level"], "medium")
        self.assertEqual(payload["intel"]["statistics"]["total_packets"], 64)
        self.assertEqual(payload["intel"]["metrics"]["bandwidth_saved_percent"], 78.5)
        self.assertEqual(payload["intel"]["threats"][0]["threat_id"], "threat-contract-001")
        self.assertEqual(payload["intel"]["threats"][0]["title"], "Botnet")
        self.assertEqual(payload["intel"]["threats"][0]["category"], "Beaconing")
        self.assertEqual(
            payload["intel"]["threats"][0]["evidence"]["flow_metadata"]["packet_count"],
            8,
        )
        self.assertEqual(
            payload["intel"]["context"]["analysis_constraints"],
            {
                "max_time_window_s": 60,
                "max_packet_count": 10,
                "max_token_length": 690,
            },
        )

    def test_edge_report_mapper_output_validates_against_central_contract(self):
        model = EdgeReportIn(**build_payload())
        self.assertEqual(model.edge_id, "edge1")
        self.assertEqual(model.report_id, "task-contract-001")
        self.assertEqual(model.intel.schema_version, "edge-intel/v1")
        record = model.to_record()
        self.assertEqual(record["edge_id"], "edge1")
        self.assertEqual(record["report_id"], "task-contract-001")
        self.assertEqual(record["report"]["summary"]["threat_count"], 1)
        self.assertEqual(
            record["report"]["context"]["analysis_constraints"]["max_packet_count"],
            10,
        )

    def test_forbidden_payload_like_fields_are_rejected_by_central_contract(self):
        payload = build_payload()
        payload["intel"]["context"]["payload_hex"] = "deadbeef"

        with self.assertRaises(ValueError):
            EdgeReportIn(**payload)

        self.assertIn("payloadhex", DENIED_INTEL_FIELDS)
        self.assertIn("rawpcap", DENIED_INTEL_FIELDS)
        self.assertIn("packethex", DENIED_INTEL_FIELDS)

    def test_event_package_contract_validates_expected_shape(self):
        payload = build_event_package_payload()
        model = EventPackageIn(**payload)

        self.assertEqual(model.edge_id, "edge1")
        self.assertEqual(model.event_id, "event-contract-001")
        self.assertEqual(model.event.edge_assessment["edge_label"], "Botnet")
        self.assertEqual(
            model.event.retrieval_handle["available_levels"],
            ["summary_plus"],
        )

    def test_event_package_rejects_forbidden_payload_like_fields(self):
        payload = build_event_package_payload()
        payload["event"]["lightweight_evidence"]["payload_hex"] = "deadbeef"

        with self.assertRaises(ValueError):
            EventPackageIn(**payload)

    def test_event_package_with_case_id_still_rejects_forbidden_payload_like_fields(self):
        payload = build_event_package_payload()
        payload["edge_id"] = "edge2"
        payload["event_id"] = "event-contract-002"
        payload["flow_id"] = "flow-contract-002"
        payload["session_id"] = "session-contract-002"
        payload["case_id"] = "case-shared-001"
        payload["event"]["identity"].update(
            {
                "event_id": "event-contract-002",
                "edge_id": "edge2",
                "flow_id": "flow-contract-002",
                "session_id": "session-contract-002",
            }
        )
        payload["event"]["local_context"]["payload_hex"] = "deadbeef"

        with self.assertRaises(ValueError):
            EventPackageIn(**payload)

    def test_correction_record_contract_captures_fact_store_fields(self):
        model = CorrectionRecord(
            record_id="corr-001",
            case_id="case-001",
            event_id="event-contract-001",
            edge_id="edge1",
            flow_id="flow-contract-001",
            edge_label="Botnet",
            edge_confidence=0.93,
            central_label="C2",
            central_confidence=0.97,
            correction_reason="Cross-edge signals indicate a C2 campaign.",
            initial_evidence_summary={"edge_label": "Botnet"},
            retrieved_context_summary={"peer_edges": ["edge2"]},
            model_versions={"edge": "edge-v1", "central": "central-v1"},
            review_status="confirmed",
            created_at="2026-04-12T10:05:00+00:00",
        )

        self.assertEqual(model.central_label, "C2")
        self.assertEqual(model.review_status, "confirmed")
        self.assertEqual(model.model_versions["central"], "central-v1")

    def test_correction_record_rejects_nested_forbidden_payload_fields(self):
        with self.assertRaises(ValueError):
            CorrectionRecord(
                record_id="corr-raw",
                case_id="case-001",
                event_id="event-contract-001",
                edge_id="edge1",
                flow_id="flow-contract-001",
                edge_label="Botnet",
                central_label="C2",
                correction_reason="synthetic guard test",
                initial_evidence_summary={
                    "nested": {"payload_hex": "synthetic-marker-only"}
                },
            )

    def test_central_action_allowlist_is_subset_of_edge_supported_actions(self):
        from central_contract_app.agent.tools.dispatch_edge_action import (
            ALLOWED_ACTION_TYPES,
        )

        self.assertTrue(
            set(ALLOWED_ACTION_TYPES).issubset(
                set(edge_observation.SUPPORTED_ACTION_TYPES)
            )
        )

    def test_ack_at_is_current_backend_and_frontend_wire_field(self):
        self.assertIn("ack_at", central_models.CaseActionRecord.model_fields)
        self.assertNotIn(
            "acknowledged_at",
            central_models.CaseActionRecord.model_fields,
        )
        api_types = (
            CENTRAL_DIR.parents[0]
            / "console"
            / "frontend"
            / "src"
            / "types"
            / "api.ts"
        ).read_text(encoding="utf-8")
        action_ledger = (
            CENTRAL_DIR.parents[0]
            / "console"
            / "frontend"
            / "src"
            / "components"
            / "CaseActionLedger.tsx"
        ).read_text(encoding="utf-8")
        self.assertIn("ack_at", api_types)
        self.assertIn("action.ack_at", action_ledger)
        self.assertNotIn("acknowledged_at", api_types)
        self.assertNotIn("acknowledged_at", action_ledger)

    def test_architecture_doc_describes_event_package_and_dual_loops(self):
        text = read_docs(
            "architecture/overview.md",
            "architecture/edge.md",
            "architecture/central.md",
            "architecture/data-boundary.md",
        )
        lowered = text.lower()

        self.assertIn("event package", lowered)
        self.assertIn("retrieval handle", lowered)
        # central-agent agent-loop stages (post tool-calling refactor)
        self.assertIn("ingest", lowered)
        self.assertIn("investigate", lowered)
        self.assertIn("adjudicate", lowered)
        self.assertIn("resolve", lowered)
        self.assertIn("advise", lowered)
        self.assertIn("centralagentrunner", lowered)
        # edge-agent detection loop stages
        self.assertIn("sense", lowered)
        self.assertIn("filter", lowered)
        self.assertIn("analyze", lowered)
        self.assertIn("fuse", lowered)
        self.assertIn("report", lowered)
        self.assertIn("act", lowered)
        self.assertIn("edge_action_dispatched", lowered)
        self.assertIn("tool_executed", lowered)

    def test_api_spec_mentions_case_collaboration_and_training_rule(self):
        text = read_docs(
            "contracts/api.md",
            "contracts/event-package.md",
            "contracts/case-collaboration.md",
        )
        lowered = text.lower()

        self.assertIn("/api/v1/events", text)
        self.assertIn("/api/v1/cases", text)
        self.assertIn("/api/v1/cases/{case_id}", text)
        self.assertIn("/api/v1/cases/{case_id}/review", text)
        self.assertIn("/api/v1/events/{event_id}/context", text)
        self.assertIn("/api/v1/actions", text)
        self.assertIn("correction record", lowered)
        self.assertIn("training deferred", lowered)
        self.assertIn("export reserved", lowered)

    def test_api_spec_case_detail_examples_use_runtime_review_shapes(self):
        text = read_docs("contracts/case-collaboration.md")

        self.assertIn('"decision": "request_more_context"', text)
        self.assertIn('"entry_type": "edge_action_dispatched"', text)
        self.assertIn('"action_type": "increase_observation"', text)
        self.assertIn('"resolution_reason"', text)
        self.assertIn('"review_scope"', text)

    def test_docs_only_claim_action_dispatch_when_runtime_supports_it(self):
        edge_client_text = (CENTRAL_APP_DIR / "edge_client.py").read_text(encoding="utf-8")
        main_text = (CENTRAL_APP_DIR / "main.py").read_text(encoding="utf-8")
        api_text = read_docs("contracts/api.md", "contracts/case-collaboration.md")

        self.assertIn("dispatch_action", edge_client_text)
        self.assertIn("review_case_with_runner", main_text)
        self.assertIn("edge_action_dispatched", main_text)
        self.assertIn("increase_observation", main_text)
        self.assertIn("track_entity", main_text)
        self.assertIn("POST /api/v1/actions", api_text)
        self.assertIn("由 review / investigation loop 按需触发", api_text)

    def test_deployment_doc_mentions_cache_ttl_connectivity_and_retention(self):
        text = read_docs("operations/deployment.md", "operations/verification.md")
        lowered = text.lower()

        self.assertIn("EVIDENCE_CACHE_TTL_SECONDS", text)
        self.assertIn("central-to-edge", lowered)
        self.assertIn("cases", lowered)
        self.assertIn("corrections", lowered)
        self.assertIn("backup", lowered)
        self.assertIn("retention", lowered)

    def test_deployment_doc_mentions_wp9_validation_sequence(self):
        text = read_docs("operations/deployment.md", "operations/verification.md")

        self.assertIn(".\\scripts\\test.ps1", text)
        self.assertIn("bash ./scripts/test.sh", text)
        self.assertIn("central-agent", text)
        self.assertIn("console/backend", text)
        self.assertIn("payload", text.lower())
        self.assertIn("forbidden-field", text.lower())

    def test_api_spec_documents_cross_edge_correlation_shape(self):
        text = read_docs("contracts/case-collaboration.md")

        self.assertIn("cross_edge_signal_count", text)
        self.assertIn("cross_edge_signals", text)
        self.assertIn("signal_type", text)
        self.assertIn("signal_value", text)
        self.assertIn("review_scope", text)
