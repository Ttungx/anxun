import pytest

from training.adapter_pipeline.evaluation import (
    paired_bootstrap_macro_f1_delta,
    score_predictions,
)
from training.adapter_pipeline.scripts.render_service_env import build_env_payload


def test_modelscope_launcher_consumes_frozen_task_snapshot() -> None:
    from pathlib import Path

    text = Path("training/adapter_pipeline/scripts/modelscope_train.py").read_text(encoding="utf-8")

    assert 'parser.add_argument("--prepared-dir", required=True)' in text
    assert 'parser.add_argument("--task-config", required=True)' in text
    assert "prepare_dataset.py" not in text
    assert "validation.jsonl" in text
    assert "base_evaluation.json" in text


def test_score_predictions_reports_contract_and_label_metrics() -> None:
    metrics = score_predictions(
        expected=["Malware", "Normal", "Exploit", "Normal"],
        predicted=["Malware", "Malware", "Exploit", "Normal"],
        contract_ok=[True, True, False, True],
        abstained=[False, False, False, True],
        label_universe=["Exploit", "Malware", "Normal"],
        benign_labels=["Normal"],
    )

    assert metrics["total"] == 4
    assert metrics["contract_ok_rate"] == 0.75
    assert metrics["coverage"] == 0.75
    assert metrics["abstain_rate"] == 0.25
    assert metrics["benign_false_positive_rate"] == 0.5
    assert metrics["per_label"]["Exploit"]["recall"] == 1.0
    assert metrics["confusion_matrix"]["Normal"]["__abstain__"] == 1


def test_score_predictions_rejects_misaligned_series() -> None:
    with pytest.raises(ValueError, match="lengths differ"):
        score_predictions(
            expected=["A"],
            predicted=[],
            contract_ok=[True],
        )


def test_paired_bootstrap_macro_f1_delta_is_deterministic() -> None:
    kwargs = {
        "expected": ["A", "A", "B", "B", "C", "C"],
        "candidate": ["A", "A", "B", "B", "C", "C"],
        "baseline": ["A", "B", "B", "A", "C", "A"],
        "label_universe": ["A", "B", "C"],
        "resamples": 200,
        "seed": 7,
    }

    first = paired_bootstrap_macro_f1_delta(**kwargs)
    second = paired_bootstrap_macro_f1_delta(**kwargs)

    assert first == second
    assert first["observed_delta"] > 0
    assert first["ci95_upper"] >= first["ci95_lower"]


def test_render_service_env_builds_adapter_contract() -> None:
    env = build_env_payload("edge-traffic-v1", "/models/adapter/edge-traffic-v1")

    assert "ENABLE_ADAPTERS=true" in env
    assert "DEFAULT_ADAPTER=edge-traffic-v1" in env
