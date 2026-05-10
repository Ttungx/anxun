from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
CONSOLE_BACKEND_DIR = REPO_ROOT / "console" / "backend"


def _load_scenarios_module():
    console_backend_path = str(CONSOLE_BACKEND_DIR)
    sys.path[:] = [path for path in sys.path if path != console_backend_path]
    sys.path.insert(0, console_backend_path)
    for cached in [name for name in sys.modules if name == "app" or name.startswith("app.")]:
        sys.modules.pop(cached, None)
    return importlib.import_module("app.scenarios")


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


def _scenario_pressure_check(iterations: int) -> tuple[dict[str, str], int, list[str]]:
    scenarios = _load_scenarios_module()
    manifests = scenarios.load_all_manifests()
    store = scenarios.ScenarioRunStore()
    created_runs: list[dict[str, Any]] = []

    for _ in range(iterations):
        for manifest in manifests:
            created_runs.append(store.create(manifest))

    scenario_ids = sorted({manifest.scenario_id for manifest in manifests})
    valid_runs = all(
        run.get("status") == "completed_dry_run"
        and run.get("steps")
        and run.get("expectation_report")
        for run in created_runs
    )
    expected_run_count = len(manifests) * iterations
    passed = (
        len(manifests) >= 3
        and len(created_runs) == expected_run_count
        and valid_runs
        and {"apt-lateral", "evidence-thin", "false-positive"} <= set(scenario_ids)
    )
    detail = (
        f"created {len(created_runs)} dry-run records from {len(manifests)} manifests "
        f"with iterations={iterations}"
    )
    return _check("scenario_dry_run_pressure", passed, detail), len(created_runs), scenario_ids


def build_readiness_report(*, scenario_iterations: int = 5) -> dict[str, Any]:
    pressure_check, scenario_run_count, scenario_ids = _scenario_pressure_check(scenario_iterations)
    test_script = REPO_ROOT / "scripts" / "test.sh"
    deployment_doc = REPO_ROOT / "docs" / "references" / "deployment.md"
    api_specs_doc = REPO_ROOT / "docs" / "references" / "api_specs.md"
    walkthrough_doc = REPO_ROOT / "docs" / "demo" / "agent-collaboration-walkthrough.md"
    readiness_doc = REPO_ROOT / "docs" / "demo" / "p6-readiness-checklist.md"

    checks = [
        pressure_check,
        _check(
            "full_regression_command",
            _contains_all(test_script, ("pytest", "npm", "run build")),
            "./scripts/test.sh runs pytest, frontend tests, and frontend build",
        ),
        _check(
            "observability_endpoints",
            _contains_all(deployment_doc, ("/api/v1/observability/summary", "/metrics"))
            and _contains_all(api_specs_doc, ("/api/observability/summary",)),
            "central and console observability endpoints are documented",
        ),
        _check(
            "adapter_toggle_doc",
            _contains_all(deployment_doc, ("enable_adapters=false", "enable_adapters=true", "default_adapter_path")),
            "adapter runtime stays disabled by default and documents explicit opt-in",
        ),
        _check(
            "demo_walkthrough",
            _contains_all(
                walkthrough_doc,
                (
                    "apt-lateral",
                    "evidence-thin",
                    "false-positive",
                    "correction_recorded",
                    "retrain-edge-adapter.sh",
                ),
            ),
            "demo walkthrough covers scenario, correction, and retraining loop",
        ),
        _check(
            "runtime_comparison",
            _contains_all(walkthrough_doc, ("legacy", "langgraph", "runtime comparison")),
            "demo walkthrough includes legacy/langgraph comparison",
        ),
        _check(
            "readiness_doc",
            _contains_all(
                readiness_doc,
                (
                    "./scripts/test.sh",
                    "scenario dry-run pressure",
                    "/api/observability/summary",
                    "p6_readiness_check.py",
                ),
            ),
            "P6 readiness checklist is present",
        ),
    ]

    return {
        "status": "ready" if all(check["status"] == "pass" for check in checks) else "not_ready",
        "scenario_run_count": scenario_run_count,
        "scenario_ids": scenario_ids,
        "checks": checks,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate P6 readiness contracts.")
    parser.add_argument("--scenario-iterations", type=int, default=5)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_readiness_report(scenario_iterations=args.scenario_iterations)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "ready":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
