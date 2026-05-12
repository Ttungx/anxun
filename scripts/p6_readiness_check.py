from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]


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


def _paths_absent(paths: tuple[Path, ...]) -> bool:
    return all(not path.exists() for path in paths)


def _competition_surface_check() -> tuple[dict[str, str], int, list[str]]:
    app = REPO_ROOT / "console" / "frontend" / "src" / "App.tsx"
    sidebar = REPO_ROOT / "console" / "frontend" / "src" / "components" / "SidebarNav.tsx"
    theater_page = REPO_ROOT / "console" / "frontend" / "src" / "pages" / "TheaterPage.tsx"
    workspace_page = REPO_ROOT / "console" / "frontend" / "src" / "pages" / "WorkspacePage.tsx"
    frontend_client = REPO_ROOT / "console" / "frontend" / "src" / "api" / "client.ts"
    console_backend = REPO_ROOT / "console" / "backend" / "app" / "main.py"
    central_agent = REPO_ROOT / "central-agent" / "app" / "main.py"

    surface_ids = [
        "coordination-surface",
        "ai-chat",
        "per-edge-assignment",
        "scenario-code-removed",
    ]
    passed = (
        theater_page.exists()
        and _contains_all(app, ("TheaterPage", "useState<AppSection>('theater')"))
        and _contains_all(sidebar, ("theater", "协同态势"))
        and _contains_all(workspace_page, ("Multi-Edge Assignment", "onAssignAll", "onStartAll"))
        and _contains_all(frontend_client, ("sendChatMessage", "/chat"))
        and _contains_all(console_backend, ('@app.post("/api/chat")', "ChatProxyRequest"))
        and _contains_all(central_agent, ('@app.post("/api/v1/chat"', "ChatRequest", "_chat_history"))
        and _paths_absent(
            (
                REPO_ROOT / "console" / "backend" / "app" / "scenarios",
                REPO_ROOT / "console" / "frontend" / "src" / "components" / "ScenarioLibrary.tsx",
                REPO_ROOT / "console" / "frontend" / "src" / "components" / "ScenarioRunPanel.tsx",
            )
        )
    )
    detail = (
        "verified coordination default surface, chat proxy chain, per-edge sample "
        "assignment, and scenario code removal"
    )
    return _check("competition_demo_surface", passed, detail), len(surface_ids), surface_ids


def build_readiness_report(*, scenario_iterations: int = 5) -> dict[str, Any]:
    del scenario_iterations

    surface_check, demo_surface_count, demo_surface_ids = _competition_surface_check()
    test_script = REPO_ROOT / "scripts" / "test.sh"
    deployment_doc = REPO_ROOT / "docs" / "references" / "deployment.md"
    api_specs_doc = REPO_ROOT / "docs" / "references" / "api_specs.md"
    overhaul_plan = REPO_ROOT / "docs" / "superpowers" / "plans" / "2026-05-12-competition-demo-overhaul.md"
    readiness_doc = REPO_ROOT / "docs" / "demo" / "p6-readiness-checklist.md"

    checks = [
        surface_check,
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
            "competition_overhaul_plan",
            _contains_all(
                overhaul_plan,
                (
                    "TheaterPage",
                    "协同态势",
                    "POST /api/v1/chat",
                    "per-edge sample assignment",
                    "delete all scenario/dry-run code",
                ),
            ),
            "competition overhaul plan covers theater, chat, assignment, and scenario removal",
        ),
        _check(
            "readiness_doc",
            _contains_all(
                readiness_doc,
                (
                    "./scripts/test.sh",
                    "coordination surface",
                    "协同态势",
                    "/api/chat",
                    "/api/v1/chat",
                    "/api/observability/summary",
                    "p6_readiness_check.py",
                ),
            ),
            "P6 readiness checklist is present",
        ),
    ]

    return {
        "status": "ready" if all(check["status"] == "pass" for check in checks) else "not_ready",
        "demo_surface_count": demo_surface_count,
        "demo_surface_ids": demo_surface_ids,
        "checks": checks,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate P6 readiness contracts.")
    parser.add_argument(
        "--scenario-iterations",
        type=int,
        default=5,
        help="Deprecated compatibility option; scenario dry-run code was removed.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_readiness_report(scenario_iterations=args.scenario_iterations)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "ready":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
