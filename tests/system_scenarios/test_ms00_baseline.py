"""MS-00 System Scenario v0.

The module serves two purposes:

* pytest coverage for SS0-A/SS0-B;
* a dependency-free CLI that emits a machine-readable evidence report.

All data used here is synthetic.  The scenario deliberately exercises the
existing edge mapper, central API handlers, temporary SQLite store, and edge
reporting boundary without starting a service or contacting an external LLM.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib
import inspect
import json
import os
import subprocess
import sys
import tempfile
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Awaitable, Callable
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException


ROOT = Path(__file__).resolve().parents[2]
CENTRAL_APP_DIR = ROOT / "services" / "central-agent" / "app"
EDGE_APP_DIR = ROOT / "services" / "edge-agent" / "app"
DEFAULT_COMMAND = "python -m pytest tests/system_scenarios/test_ms00_baseline.py -q"
DEFAULT_REPORT_PATH = (
    ROOT / "docs" / "exec-plans" / "validation" / "ms00-ss0-report.json"
)


def _load_package_module(
    package_name: str,
    package_dir: Path,
    module_name: str,
) -> ModuleType:
    """Load a service ``app`` package under a collision-free test alias."""

    package = sys.modules.get(package_name)
    if package is None:
        package_spec = spec_from_file_location(
            package_name,
            package_dir / "__init__.py",
            submodule_search_locations=[str(package_dir)],
        )
        if package_spec is None or package_spec.loader is None:
            raise ImportError(f"Unable to load package {package_name} from {package_dir}")
        package = module_from_spec(package_spec)
        sys.modules[package_name] = package
        package_spec.loader.exec_module(package)

    full_name = f"{package_name}.{module_name}"
    existing = sys.modules.get(full_name)
    if existing is not None:
        return existing

    module_spec = spec_from_file_location(full_name, package_dir / f"{module_name}.py")
    if module_spec is None or module_spec.loader is None:
        raise ImportError(f"Unable to load {full_name} from {package_dir}")
    module = module_from_spec(module_spec)
    sys.modules[full_name] = module
    module_spec.loader.exec_module(module)
    return module


def _load_edge_report_mapper() -> ModuleType:
    name = "ms00_edge_report_mapper"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    module_spec = spec_from_file_location(name, EDGE_APP_DIR / "report_mapper.py")
    if module_spec is None or module_spec.loader is None:
        raise ImportError("Unable to load edge report mapper.")
    module = module_from_spec(module_spec)
    sys.modules[name] = module
    module_spec.loader.exec_module(module)
    return module


def _clear_package_alias(package_name: str) -> None:
    for module_name in list(sys.modules):
        if module_name == package_name or module_name.startswith(f"{package_name}."):
            sys.modules.pop(module_name, None)


def _install_edge_import_stubs(package_name: str = "app") -> None:
    """Keep SS0 runnable when optional edge-only local packages are absent."""

    if "loguru" not in sys.modules:
        try:
            __import__("loguru")
        except ImportError:
            class _DummyLogger:
                def remove(self) -> None:
                    return None

                def add(self, *args: Any, **kwargs: Any) -> None:
                    return None

                def bind(self, **kwargs: Any) -> "_DummyLogger":
                    return self

                def info(self, *args: Any, **kwargs: Any) -> None:
                    return None

                def error(self, *args: Any, **kwargs: Any) -> None:
                    return None

                def exception(self, *args: Any, **kwargs: Any) -> None:
                    return None

                def debug(self, *args: Any, **kwargs: Any) -> None:
                    return None

            sys.modules["loguru"] = SimpleNamespace(logger=_DummyLogger())

    sys.modules.setdefault(
        f"{package_name}.flow_processor",
        SimpleNamespace(
            FlowProcessor=type("FlowProcessor", (), {}),
            Flow=type("Flow", (), {}),
            FiveTuple=type("FiveTuple", (), {}),
            PacketInfo=type("PacketInfo", (), {}),
        ),
    )
    sys.modules.setdefault(
        f"{package_name}.traffic_tokenizer",
        SimpleNamespace(TrafficTokenizer=type("TrafficTokenizer", (), {})),
    )


def _git_revision() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _synthetic_edge_result(*, low_signal: bool = True) -> dict[str, Any]:
    label = "Unknown" if low_signal else "Botnet"
    return {
        "meta": {
            "timestamp": "2026-08-05T08:00:00+00:00",
            "agent_version": "ms00-synthetic-edge",
        },
        "threats": [
            {
                "five_tuple": {
                    "src_ip": "10.0.0.5",
                    "dst_ip": "8.8.8.8",
                    "src_port": 50123,
                    "dst_port": 443,
                    "protocol": "TCP",
                },
                "classification": {
                    "primary_label": label,
                    "secondary_label": "C2 Beaconing",
                    "confidence": 0.61,
                    "final_label": "Suspicious",
                    "llm_raw_label": "malformed-output",
                    "parse_status": "failed",
                    "final_reason": "LLM parse failure; fail-closed guardrail selected Suspicious.",
                    "guardrail_candidate": True,
                    "guardrail_adjusted": True,
                    "evidence_signals": ["parse_failure", "periodic_destination"],
                    "model": "synthetic-ms00",
                },
                "flow_metadata": {
                    "packet_count": 8,
                    "byte_count": 4120,
                },
                "token_info": {
                    "top_tokens": ["dns"],
                    "protocol_anomalies": ["periodic_callback"],
                    "behavior_summary": "synthetic periodic callback",
                },
            }
        ],
    }


async def _run_central_steps() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    state: dict[str, Any] = {}
    mapper = _load_edge_report_mapper()

    async def execute(
        step_id: str,
        operation: Callable[[], Any],
        *,
        evidence_level: str = "Mechanics-Only",
    ) -> Any:
        started = time.perf_counter()
        try:
            value = operation()
            if inspect.isawaitable(value):
                value = await value
            steps.append(
                {
                    "id": step_id,
                    "status": "passed",
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                    "evidence_level": evidence_level,
                    "result": value if isinstance(value, (dict, list, str, int, float, bool)) else None,
                }
            )
            return value
        except Exception as exc:  # noqa: BLE001 - report must retain injected failures
            steps.append(
                {
                    "id": step_id,
                    "status": "failed",
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                    "evidence_level": evidence_level,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
            return None

    saved_env = {
        key: os.environ.get(key)
        for key in (
            "CENTRAL_AGENT_DB_PATH",
            "CENTRAL_AGENT_BATCH_ADJUDICATOR_ENABLED",
        )
    }
    with tempfile.TemporaryDirectory(prefix="ms00-central-") as temp_dir:
        db_path = Path(temp_dir) / "central-agent.db"
        os.environ["CENTRAL_AGENT_DB_PATH"] = str(db_path)
        os.environ["CENTRAL_AGENT_BATCH_ADJUDICATOR_ENABLED"] = "false"
        try:
            central = _load_package_module(
                "ms00_central_app",
                CENTRAL_APP_DIR,
                "main",
            )
            central.store = central.ReportStore(str(db_path))
            await central.startup_event()

            package = await execute(
                "ss0-a-build-event-package",
                lambda: mapper.build_event_package(
                    _synthetic_edge_result(),
                    edge_id="edge-ms00",
                    event_id="event-ms00-001",
                    flow_id="flow-ms00-001",
                    session_id="session-ms00-001",
                    evidence_id="evidence-ms00-001",
                    available_levels=[
                        "raw_window",
                        "summary_plus",
                        "unknown",
                        "evidence_plus",
                        "correlated_flows",
                    ],
                ),
            )
            if package is None:
                return steps
            state["package"] = package

            await execute(
                "ss0-b-parse-failure-provenance",
                lambda: _assert_parse_provenance(package),
                evidence_level="Contract",
            )
            await execute(
                "ss0-b-retrieval-allowlist",
                lambda: _assert_retrieval_allowlist(package),
                evidence_level="Contract",
            )

            event_model = await execute(
                "ss0-a-event-package-validation",
                lambda: central.EventPackageIn(**package),
                evidence_level="Contract",
            )
            if event_model is None:
                return steps
            state["event_model"] = event_model

            stored = await execute(
                "ss0-a-central-ingest-and-case-assignment",
                lambda: central.create_event(event_model),
            )
            if stored is None:
                return steps
            state["stored"] = stored

            case_id = stored.case_id
            case_detail = await execute(
                "ss0-a-case-query-and-timeline",
                lambda: _query_case_and_timeline(central, case_id),
            )
            if case_detail is not None:
                state["case_detail"] = case_detail

            await execute(
                "ss0-b-nested-forbidden-key",
                lambda: _assert_nested_event_forbidden_key(central, package),
                evidence_level="Contract",
            )

            central.edge_client.request_context = AsyncMock(
                return_value={
                    "status": "stored",
                    "level": "summary_plus",
                    "payload": {"summary": {"packet_count": 8}},
                }
            )
            central.edge_client.dispatch_action = AsyncMock(
                return_value={
                    "status": "accepted",
                    "action_type": "increase_observation",
                    "case_id": case_id,
                    "event_id": stored.event_id,
                    "tracking_ttl_seconds": 900,
                }
            )
            review_and_ack = await execute(
                "ss0-a-action-persistence-and-ack-at",
                lambda: _review_and_ack_action(central, case_id),
            )
            if review_and_ack is not None:
                state["review_and_ack"] = review_and_ack

            await execute(
                "ss0-b-duplicate-event-conflict-no-repeat-write",
                lambda: _assert_duplicate_event_conflict(central, event_model, case_id),
            )

            await execute(
                "ss0-b-external-llm-unavailable",
                lambda: _assert_external_llm_unavailable(central),
                evidence_level="Contract",
            )

            await execute(
                "ss0-b-llm-egress-fields-and-size",
                lambda: _assert_llm_egress_boundaries(central),
                evidence_level="Contract",
            )
        finally:
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    return steps


def _assert_parse_provenance(package: dict[str, Any]) -> dict[str, Any]:
    assessment = package["event"]["edge_assessment"]
    expected = {
        "parse_status": "failed",
        "llm_raw_label": "malformed-output",
        "final_label": "Suspicious",
        "guardrail_candidate": True,
        "guardrail_adjusted": True,
    }
    for key, value in expected.items():
        assert assessment[key] == value, (key, assessment)
    assert "parse failure" in assessment["final_reason"].lower()
    return {key: assessment[key] for key in expected}


def _assert_retrieval_allowlist(package: dict[str, Any]) -> dict[str, Any]:
    levels = package["event"]["retrieval_handle"]["available_levels"]
    assert levels == ["summary_plus", "evidence_plus", "correlated_flows"]
    return {"available_levels": levels}


async def _review_and_ack_action(central: ModuleType, case_id: str) -> dict[str, Any]:
    review = await central.review_case(case_id)
    assert review.decision == "request_more_context"
    action_list = await central.list_case_actions(case_id, limit=100)
    assert len(action_list.actions) == 1
    action = action_list.actions[0]
    assert action.action_type == "increase_observation"
    assert action.ack_at is None
    ack = await central.ack_case_action(
        case_id,
        action.action_id,
        central.ActionAckRequest(
            applied=False,
            ack_payload={"reason": "synthetic edge received action"},
        ),
    )
    assert ack.action.ack_at
    assert ack.action.status == "ack"
    detail = await central.get_case(case_id)
    timeline_types = [
        entry["entry_type"] if isinstance(entry, dict) else entry.entry_type
        for entry in detail.timeline
    ]
    assert "event_ingested" in timeline_types
    assert "context_requested" in timeline_types
    assert "edge_action_dispatched" in timeline_types
    assert "action_acknowledged" in timeline_types
    return {
        "decision": review.decision,
        "action_type": action.action_type,
        "action_status": ack.action.status,
        "ack_at_present": bool(ack.action.ack_at),
        "timeline_types": timeline_types,
    }


async def _assert_duplicate_event_conflict(
    central: ModuleType,
    event_model: Any,
    case_id: str,
) -> dict[str, Any]:
    try:
        await central.create_event(event_model)
    except HTTPException as exc:
        assert exc.status_code == 409
        assert exc.detail["error_code"] == "EVENT_ID_CONFLICT"
        detail = await central.get_case(case_id)
        assert len(detail.events) == 1
        return {
            "status_code": exc.status_code,
            "error_code": exc.detail["error_code"],
            "event_count_after_conflict": len(detail.events),
        }
    raise AssertionError("duplicate event did not produce EVENT_ID_CONFLICT")


def _assert_nested_event_forbidden_key(
    central: ModuleType,
    package: dict[str, Any],
) -> dict[str, Any]:
    bad_package = copy.deepcopy(package)
    bad_package["event"]["lightweight_evidence"]["nested"] = {
        "payload_hex": "synthetic-marker-only"
    }
    try:
        central.EventPackageIn(**bad_package)
    except ValueError:
        return {"rejected": True, "field": "nested.payload_hex"}
    raise AssertionError("nested forbidden event field was accepted")


async def _assert_external_llm_unavailable(central: ModuleType) -> dict[str, Any]:
    original_base_url = central.llm_client.base_url
    original_api_key = central.llm_client.api_key
    central.llm_client.base_url = ""
    central.llm_client.api_key = ""
    try:
        try:
            await central.llm_client.chat(
                messages=[{"role": "user", "content": "synthetic status"}]
            )
        except HTTPException as exc:
            assert exc.status_code == 503
            assert exc.detail["error_code"] == "EXTERNAL_LLM_NOT_CONFIGURED"
            return {
                "status_code": exc.status_code,
                "error_code": exc.detail["error_code"],
            }
        raise AssertionError("unconfigured External LLM did not return unavailable")
    finally:
        central.llm_client.base_url = original_base_url
        central.llm_client.api_key = original_api_key


def _assert_llm_egress_boundaries(central: ModuleType) -> dict[str, Any]:
    llm_module = sys.modules["ms00_central_app.llm_client"]
    valid = {
        "model": "synthetic-model",
        "temperature": 0.1,
        "messages": [
            {
                "role": "user",
                "content": json.dumps({"summary": {"label": "Suspicious"}}),
            }
        ],
    }
    llm_module.validate_llm_egress_payload(
        valid,
        max_egress_bytes=4096,
        max_message_bytes=1024,
    )

    rejected_fields = copy.deepcopy(valid)
    rejected_fields["debug"] = "must not leave central"
    try:
        llm_module.validate_llm_egress_payload(rejected_fields)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown LLM egress field was accepted")

    oversized = copy.deepcopy(valid)
    oversized["messages"][0]["content"] = "x" * 32
    try:
        llm_module.validate_llm_egress_payload(
            oversized,
            max_egress_bytes=4096,
            max_message_bytes=16,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("oversized LLM message was accepted")

    nested_raw = copy.deepcopy(valid)
    nested_raw["messages"][0]["content"] = json.dumps(
        {"evidence": {"packet_hex": "synthetic-marker-only"}}
    )
    try:
        llm_module.validate_llm_egress_payload(nested_raw)
    except ValueError:
        pass
    else:
        raise AssertionError("nested raw-like LLM egress field was accepted")
    return {
        "allowed_fields": sorted(llm_module.ALLOWED_EGRESS_FIELDS),
        "max_egress_bytes": llm_module.DEFAULT_MAX_EGRESS_BYTES,
        "max_message_bytes": llm_module.DEFAULT_MAX_MESSAGE_BYTES,
    }


async def _run_edge_reporting_failure_step() -> dict[str, Any]:
    saved_app_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "app" or name.startswith("app.")
    }
    _clear_package_alias("app")
    _install_edge_import_stubs("app")
    service_dir = str(EDGE_APP_DIR.parent)
    original_sys_path = list(sys.path)
    if service_dir not in sys.path:
        sys.path.insert(0, service_dir)
    try:
        edge = importlib.import_module("app.main")
    finally:
        sys.path[:] = original_sys_path
    edge.tasks.clear()
    task = edge.Task(
        task_id="task-ms00-central-unreachable",
        pcap_path="/tmp/synthetic-ms00.pcap",
        pcap_size=128,
    )
    edge.tasks[task.task_id] = task

    report_mock = AsyncMock(
        return_value={
            "status": "failed",
            "error_code": "CENTRAL_REPORT_UPLOAD_FAILED",
            "message": "injected central outage",
        }
    )
    event_mock = AsyncMock(
        return_value={
            "status": "failed",
            "error_code": "CENTRAL_EVENT_UPLOAD_FAILED",
            "message": "injected central outage",
        }
    )
    original_report = edge.central_reporter.report
    original_report_event = edge.central_reporter.report_event
    edge.central_reporter.report = report_mock
    edge.central_reporter.report_event = event_mock
    flow_processor = SimpleNamespace(
        process_pcap=lambda _: ([], {"total_packets": 1}),
    )
    try:
        with patch.object(edge, "FlowProcessor", return_value=flow_processor), patch.object(
            edge,
            "TrafficTokenizer",
            return_value=SimpleNamespace(),
        ):
            await edge.run_detection_pipeline(task.task_id)
    finally:
        edge.central_reporter.report = original_report
        edge.central_reporter.report_event = original_report_event
        edge.tasks.clear()
        _clear_package_alias("app")
        sys.modules.update(saved_app_modules)

    assert task.status == edge.TaskStage.COMPLETED
    assert task.stage == edge.TaskStage.COMPLETED
    reporting = task.result["meta"]["central_reporting"]
    assert reporting["status"] == "failed"
    assert reporting["error_code"] == "CENTRAL_EVENT_UPLOAD_FAILED"
    return {
        "terminal_state": str(task.status),
        "reporting_status": reporting["status"],
        "error_code": reporting["error_code"],
        "report_calls": report_mock.await_count,
        "event_calls": event_mock.await_count,
    }


def run_scenarios(*, command: str = DEFAULT_COMMAND) -> dict[str, Any]:
    started = time.perf_counter()
    steps: list[dict[str, Any]] = []
    failure_injection = [
        "nested synthetic payload_hex in EventPackageIn",
        "duplicate event_id submitted twice",
        "injected central reporting failure in edge pipeline",
        "External LLM base URL and API key cleared",
        "malformed synthetic LLM label with fail-closed Suspicious label",
        "unknown and oversized External LLM egress fields",
    ]

    try:
        central_steps = asyncio.run(_run_central_steps())
        steps.extend(central_steps)
    except Exception as exc:  # noqa: BLE001 - retain runner-level failure evidence
        steps.append(
            {
                "id": "ss0-central-runner-bootstrap",
                "status": "failed",
                "evidence_level": "Mechanics-Only",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        )

    started_edge = time.perf_counter()
    try:
        edge_result = asyncio.run(_run_edge_reporting_failure_step())
        steps.append(
            {
                "id": "ss0-b-edge-terminal-state-on-reporting-failure",
                "status": "passed",
                "elapsed_ms": round((time.perf_counter() - started_edge) * 1000, 3),
                "evidence_level": "Mechanics-Only",
                "result": edge_result,
            }
        )
    except Exception as exc:  # noqa: BLE001 - report injected failure details
        steps.append(
            {
                "id": "ss0-b-edge-terminal-state-on-reporting-failure",
                "status": "failed",
                "elapsed_ms": round((time.perf_counter() - started_edge) * 1000, 3),
                "evidence_level": "Mechanics-Only",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        )

    report = {
        "schema_version": "ms00-system-scenario/v1",
        "milestone": "MS-00",
        "scenario": "SS0-A/SS0-B",
        "status": "passed" if all(step["status"] == "passed" for step in steps) else "failed",
        "revision": _git_revision(),
        "worktree": "dirty",
        "command": command,
        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        "steps": steps,
        "failure_injection": failure_injection,
        "evidence_level": "Mechanics-Only",
        "known_limits": [
            "Synthetic result only; no detection-quality or generalization claim.",
            "No GPU, Docker, vLLM, real pcap, model weight, or external LLM used.",
            "Edge outage uses injected reporter failure; network transport is not exercised.",
            "External LLM egress guard is field/key/size based; content-level DLP remains debt.",
        ],
        "evidence_debt": [
            "ED-00-05: no real external LLM baseline/evaluation report.",
            "ED-00-06: content-level payload DLP is not implemented.",
            "Historical model results without immutable hash/split/report remain unverified-history.",
        ],
    }
    return report


def _query_case_and_timeline(central: ModuleType, case_id: str) -> Awaitable[dict[str, Any]]:
    async def query() -> dict[str, Any]:
        case_list = await central.list_cases(limit=20, status=None)
        assert any(item.case_id == case_id for item in case_list.cases)
        detail = await central.get_case(case_id)
        timeline = await central.get_case_timeline(
            case_id,
            role=None,
            since=None,
            limit=200,
        )
        assert len(detail.events) == 1
        assert timeline.entries
        assert timeline.entries[0].entry_type == "event_ingested"
        return {
            "case_id": case_id,
            "case_count": len(case_list.cases),
            "event_count": len(detail.events),
            "timeline_types": [entry.entry_type for entry in timeline.entries],
        }

    return query()


def test_ms00_system_scenarios_pass_and_emit_machine_readable_shape() -> None:
    report = run_scenarios()
    assert report["status"] == "passed", json.dumps(
        report,
        ensure_ascii=False,
        indent=2,
    )
    assert report["revision"]
    assert report["command"]
    assert report["duration_ms"] >= 0
    assert report["steps"]
    assert all("id" in step and "status" in step for step in report["steps"])
    assert report["failure_injection"]
    assert report["evidence_level"] == "Mechanics-Only"
    assert report["known_limits"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write the JSON report to this path in addition to stdout.",
    )
    args = parser.parse_args(argv)
    command = (
        " ".join([sys.executable, sys.argv[0], *sys.argv[1:]])
        if argv is None
        else DEFAULT_COMMAND
    )
    report = run_scenarios(command=command)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    print(rendered, end="")
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
