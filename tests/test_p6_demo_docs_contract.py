from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_agent_collaboration_walkthrough_covers_full_demo_loop():
    text = (ROOT / "docs/demo/agent-collaboration-walkthrough.md").read_text(encoding="utf-8")
    lowered = text.lower()

    for phrase in (
        "协同态势",
        "live topology",
        "agent collaboration timeline",
        "AI chat",
        "/api/chat",
        "/api/v1/chat",
        "degraded",
        "per-edge sample assignment",
        "real edge-agent detection tasks",
        "scenario",
        "dry-run",
        "deleted",
    ):
        assert phrase.lower() in lowered


def test_deployment_doc_mentions_p6_observability_and_adapter_toggle():
    text = (ROOT / "docs/references/deployment.md").read_text(encoding="utf-8")
    lowered = text.lower()

    assert "/metrics" in text
    assert "/api/v1/observability/summary" in text
    assert "enable_adapters=false" in lowered
    assert "enable_adapters=true" in lowered
    assert "default_adapter_path" in lowered


def test_p6_readiness_checklist_locks_demo_regression_and_pressure_gates():
    text = (ROOT / "docs/demo/p6-readiness-checklist.md").read_text(encoding="utf-8")
    lowered = text.lower()

    for phrase in (
        "./scripts/test.sh",
        "npm --prefix console/frontend run build",
        "/api/v1/observability/summary",
        "/api/observability/summary",
        "/metrics",
        "coordination surface",
        "协同态势",
        "/api/chat",
        "/api/v1/chat",
        "per-edge sample assignment",
        "enable_adapters=false",
        "enable_adapters=true",
        "p6_readiness_check.py",
    ):
        assert phrase.lower() in lowered
