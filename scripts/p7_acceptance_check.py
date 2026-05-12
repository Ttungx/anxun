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
    p6_checklist_doc = REPO_ROOT / "docs" / "demo" / "p6-readiness-checklist.md"
    p7_runbook_doc = REPO_ROOT / "docs" / "demo" / "p7-acceptance-runbook.md"
    overhaul_plan = REPO_ROOT / "docs" / "superpowers" / "plans" / "2026-05-12-competition-demo-overhaul.md"

    demo_surface_ids = set(p6_report.get("demo_surface_ids", []))
    required_surfaces = {
        "coordination-surface",
        "ai-chat",
        "per-edge-assignment",
        "scenario-code-removed",
    }
    p6_checks = p6_report.get("checks", [])

    checks = [
        _check(
            "p6_readiness",
            p6_report.get("status") == "ready"
            and all(check.get("status") == "pass" for check in p6_checks),
            "P6 readiness report is ready and all P6 checks pass",
        ),
        _check(
            "demo_day_surface_coverage",
            required_surfaces <= demo_surface_ids
            and p6_report.get("demo_surface_count", 0) >= len(required_surfaces),
            "coordination surface covers topology, chat, assignment, and scenario removal",
        ),
        _check(
            "theater_storyboard",
            _contains_all(
                overhaul_plan,
                (
                    "live topology",
                    "agent collaboration timeline",
                    "AI chat",
                    "per-edge sample assignment",
                ),
            ),
            "competition plan documents the theater storyboard",
        ),
        _check(
            "chat_handoff",
            _contains_all(
                p7_runbook_doc,
                (
                    "/api/chat",
                    "/api/v1/chat",
                    "llm",
                    "degraded",
                ),
            ),
            "handoff material covers chat proxy and LLM degraded mode",
        ),
        _check(
            "scenario_removal_handoff",
            _contains_all(
                p7_runbook_doc,
                (
                    "scenario",
                    "dry-run",
                    "deleted",
                    "协同态势",
                ),
            ),
            "handoff material states scenario/dry-run replacement",
        ),
        _check(
            "handoff_runbook",
            _contains_all(
                p7_runbook_doc,
                (
                    "p7_acceptance_check.py",
                    "./scripts/test.sh",
                    "协同态势",
                    "per-edge sample assignment",
                    "AI chat",
                    "scenario",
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
        "demo_surface_count": p6_report.get("demo_surface_count", 0),
        "demo_surface_ids": sorted(demo_surface_ids),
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
    parser.add_argument(
        "--scenario-iterations",
        type=int,
        default=5,
        help="Deprecated compatibility option; scenario dry-run code was removed.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_acceptance_report(scenario_iterations=args.scenario_iterations)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "accepted":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
