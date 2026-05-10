from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_p7_acceptance_runbook_covers_final_handoff_gates():
    text = (ROOT / "docs/demo/p7-acceptance-runbook.md").read_text(encoding="utf-8")
    lowered = text.lower()

    for phrase in (
        "p7_acceptance_check.py",
        "./scripts/test.sh",
        "apt-lateral",
        "evidence-thin",
        "false-positive",
        "context_requested",
        "context_attached",
        "case_reviewed",
        "action_dispatched",
        "action_acknowledged",
        "observation_adjusted",
        "legacy",
        "langgraph",
        "80%",
        "correction_recorded",
        "export_corrections_to_training.py",
        "retrain-edge-adapter.sh",
    ):
        assert phrase.lower() in lowered


def test_p6_readiness_checklist_links_p7_acceptance_gate():
    text = (ROOT / "docs/demo/p6-readiness-checklist.md").read_text(encoding="utf-8")
    lowered = text.lower()

    assert "p7" in lowered
    assert "p7_acceptance_check.py" in lowered
