from importlib import import_module


def test_p6_readiness_report_covers_completion_gates():
    module = import_module("scripts.p6_readiness_check")

    report = module.build_readiness_report(scenario_iterations=3)
    checks = {item["check_id"]: item for item in report["checks"]}

    assert report["status"] == "ready"
    assert report["demo_surface_count"] >= 4
    assert {
        "coordination-surface",
        "ai-chat",
        "per-edge-assignment",
        "scenario-code-removed",
    } <= set(report["demo_surface_ids"])

    for check_id in (
        "competition_demo_surface",
        "full_regression_command",
        "observability_endpoints",
        "adapter_toggle_doc",
        "competition_overhaul_plan",
        "readiness_doc",
    ):
        assert checks[check_id]["status"] == "pass"
