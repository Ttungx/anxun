from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import p6_readiness_check  # noqa: E402


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _contains_all(path: Path, phrases: tuple[str, ...]) -> bool:
    text = _read_text(path).lower()
    return bool(text) and all(phrase.lower() in text for phrase in phrases)


def _check(check_id: str, passed: bool, detail: str) -> dict[str, str]:
    return {
        "check_id": check_id,
        "status": "pass" if passed else "fail",
        "detail": detail,
    }


def build_acceptance_report(*, scenario_iterations: int = 5) -> dict[str, Any]:
    p6_report = p6_readiness_check.build_readiness_report(
        scenario_iterations=scenario_iterations
    )
    walkthrough_doc = REPO_ROOT / "docs" / "demo" / "agent-collaboration-walkthrough.md"
    p6_checklist_doc = REPO_ROOT / "docs" / "demo" / "p6-readiness-checklist.md"
    p7_runbook_doc = REPO_ROOT / "docs" / "demo" / "p7-acceptance-runbook.md"
    master_plan = REPO_ROOT.parent / ".windsurf" / "plans" / "agent-collab-end-cloud-upgrade-7c1678.md"

    scenario_ids = set(p6_report.get("scenario_ids", []))
    required_scenarios = {"apt-lateral", "evidence-thin", "false-positive"}
    p6_checks = p6_report.get("checks", [])

    checks = [
        _check(
            "p6_readiness",
            p6_report.get("status") == "ready"
            and all(check.get("status") == "pass" for check in p6_checks),
            "P6 readiness report is ready and all P6 checks pass",
        ),
        _check(
            "demo_day_scenario_coverage",
            required_scenarios <= scenario_ids
            and p6_report.get("scenario_run_count", 0)
            >= len(required_scenarios) * scenario_iterations,
            "dry-run pressure covers apt-lateral, evidence-thin, and false-positive",
        ),
        _check(
            "timeline_chain",
            _contains_all(
                walkthrough_doc,
                (
                    "context_requested",
                    "context_attached",
                    "case_reviewed",
                    "action_dispatched",
                    "action_acknowledged",
                    "observation_adjusted",
                ),
            ),
            "walkthrough documents the full collaboration timeline chain",
        ),
        _check(
            "runtime_comparison",
            _contains_all(walkthrough_doc, ("legacy", "langgraph", "runtime comparison")),
            "walkthrough covers legacy and langgraph runtime comparison",
        ),
        _check(
            "evidence_savings",
            _contains_all(master_plan, ("evidence ladder", "节省比例 ≥ 80%"))
            or _contains_all(p7_runbook_doc, ("evidence ladder", "80%")),
            "handoff material states the evidence savings threshold",
        ),
        _check(
            "human_correction_loop",
            _contains_all(
                walkthrough_doc,
                (
                    "correction_recorded",
                    "export_corrections_to_training.py",
                    "retrain-edge-adapter.sh",
                ),
            ),
            "walkthrough covers correction export and adapter retraining handoff",
        ),
        _check(
            "handoff_runbook",
            _contains_all(
                p7_runbook_doc,
                (
                    "p7_acceptance_check.py",
                    "./scripts/test.sh",
                    "apt-lateral",
                    "evidence-thin",
                    "false-positive",
                    "legacy",
                    "langgraph",
                    "correction_recorded",
                ),
            )
            and _contains_all(p6_checklist_doc, ("p7", "p7_acceptance_check.py")),
            "P7 handoff runbook and P6 checklist link the final acceptance gate",
        ),
    ]

    return {
        "status": "accepted" if all(check["status"] == "pass" for check in checks) else "blocked",
        "phase": "P7",
        "p6_status": p6_report.get("status", "unknown"),
        "scenario_run_count": p6_report.get("scenario_run_count", 0),
        "scenario_ids": sorted(scenario_ids),
        "checks": checks,
        "handoff": {
            "runbook": "docs/demo/p7-acceptance-runbook.md",
            "regression_command": "./scripts/test.sh",
            "acceptance_command": (
                "python3 scripts/p7_acceptance_check.py --scenario-iterations 5"
            ),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate P7 handoff acceptance gates.")
    parser.add_argument("--scenario-iterations", type=int, default=5)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_acceptance_report(scenario_iterations=args.scenario_iterations)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "accepted":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
