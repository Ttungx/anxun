import json
import subprocess
import sys
from importlib import import_module


def test_p7_acceptance_report_covers_demo_day_handoff_gates():
    module = import_module("scripts.p7_acceptance_check")

    report = module.build_acceptance_report(scenario_iterations=3)
    checks = {item["check_id"]: item for item in report["checks"]}

    assert report["status"] == "accepted"
    assert report["phase"] == "P7"
    assert report["p6_status"] == "ready"
    assert report["scenario_run_count"] >= 9
    assert report["handoff"]["runbook"] == "docs/demo/p7-acceptance-runbook.md"
    assert report["handoff"]["regression_command"] == "./scripts/test.sh"
    assert "p7_acceptance_check.py" in report["handoff"]["acceptance_command"]

    for check_id in (
        "p6_readiness",
        "demo_day_scenario_coverage",
        "timeline_chain",
        "runtime_comparison",
        "evidence_savings",
        "human_correction_loop",
        "handoff_runbook",
    ):
        assert checks[check_id]["status"] == "pass"


def test_p7_acceptance_cli_emits_json_report():
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/p7_acceptance_check.py",
            "--scenario-iterations",
            "3",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    report = json.loads(completed.stdout)

    assert report["status"] == "accepted"
    assert report["phase"] == "P7"
