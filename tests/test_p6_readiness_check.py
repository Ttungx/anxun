from importlib import import_module


def test_p6_readiness_report_covers_completion_gates():
    module = import_module("scripts.p6_readiness_check")

    report = module.build_readiness_report(scenario_iterations=3)
    checks = {item["check_id"]: item for item in report["checks"]}

    assert report["status"] == "ready"
    assert report["scenario_run_count"] >= 9
    assert {"apt-lateral", "evidence-thin", "false-positive"} <= set(report["scenario_ids"])

    for check_id in (
        "scenario_dry_run_pressure",
        "full_regression_command",
        "observability_endpoints",
        "adapter_toggle_doc",
        "demo_walkthrough",
        "runtime_comparison",
        "readiness_doc",
    ):
        assert checks[check_id]["status"] == "pass"
