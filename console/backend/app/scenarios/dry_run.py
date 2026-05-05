from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from .manifest_schema import ScenarioManifest


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def scenario_summary(manifest: ScenarioManifest) -> dict:
    return {
        "scenario_id": manifest.scenario_id,
        "title": manifest.title,
        "summary": manifest.summary,
        "target_edges": manifest.target_edges,
        "step_count": len(manifest.steps),
        "tags": manifest.tags,
        "expected_review_decision": manifest.expectations.expected_review_decision,
        "expected_action_types": manifest.expectations.expected_action_types,
        "requires_context_request": manifest.expectations.requires_context_request,
    }


def scenario_detail(manifest: ScenarioManifest) -> dict:
    return manifest.model_dump()


def expectation_report(manifest: ScenarioManifest) -> list[dict]:
    expectations = manifest.expectations
    return [
        {
            "check_id": "min_case_count",
            "label": "Minimum case count",
            "expected": expectations.min_case_count,
            "status": "dry_run_ready" if expectations.min_case_count > 0 else "not_applicable",
            "note": "Dry-run records the case-count expectation without querying central-agent.",
        },
        {
            "check_id": "min_cross_edge_signal_count",
            "label": "Minimum cross-edge signal count",
            "expected": expectations.min_cross_edge_signal_count,
            "status": "dry_run_ready" if expectations.min_cross_edge_signal_count > 0 else "not_applicable",
            "note": "Dry-run records the cross-edge signal expectation without querying central-agent.",
        },
        {
            "check_id": "expected_review_decision",
            "label": "Expected review decision",
            "expected": expectations.expected_review_decision,
            "status": "dry_run_ready" if expectations.expected_review_decision else "not_applicable",
            "note": "Dry-run records the review decision expected from a real scenario run.",
        },
        {
            "check_id": "expected_action_types",
            "label": "Expected action types",
            "expected": expectations.expected_action_types,
            "status": "dry_run_ready" if expectations.expected_action_types else "not_applicable",
            "note": "Dry-run records expected central-to-edge actions without dispatching them.",
        },
        {
            "check_id": "requires_context_request",
            "label": "Requires context request",
            "expected": expectations.requires_context_request,
            "status": "dry_run_ready" if expectations.requires_context_request else "not_applicable",
            "note": "Dry-run records whether context retrieval should appear in a real run.",
        },
    ]


def dry_run_step(step) -> dict:
    has_pcap = bool(step.pcap_path)
    return {
        "step_id": step.step_id,
        "edge_id": step.edge_id,
        "sample": step.sample,
        "expected_label": step.expected_label,
        "expected_agent_effect": step.expected_agent_effect,
        "delay_seconds": step.delay_seconds,
        "status": "completed_dry_run" if has_pcap else "skipped_no_pcap",
        "dry_run_note": (
            "Step represented in dry-run only; pcap_path is present but no upload is performed."
            if has_pcap
            else "Step represented in dry-run only; skipped_no_pcap because the manifest has no pcap_path."
        ),
    }


def build_dry_run(manifest: ScenarioManifest) -> dict:
    now = utc_now_iso()
    return {
        "run_id": f"scenario-run-{uuid4().hex}",
        "scenario_id": manifest.scenario_id,
        "status": "completed_dry_run",
        "created_at": now,
        "updated_at": now,
        "scenario_title": manifest.title,
        "summary": manifest.summary,
        "target_edges": manifest.target_edges,
        "steps": [dry_run_step(step) for step in manifest.steps],
        "expectation_report": expectation_report(manifest),
    }


class ScenarioRunStore:
    def __init__(self):
        self._runs: dict[str, dict] = {}

    def clear(self) -> None:
        self._runs.clear()

    def create(self, manifest: ScenarioManifest) -> dict:
        run = build_dry_run(manifest)
        self._runs[run["run_id"]] = run
        return run

    def get(self, run_id: str) -> dict | None:
        return self._runs.get(run_id)
