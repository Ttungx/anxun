import pytest

from training.adapter_pipeline.scripts.evaluate_candidate_gate import evaluate_gate


def _model_report(predictions: list[str]) -> dict:
    gold = ["A", "A", "B", "B", "C", "C"]
    return {
        "task_id": "task/v1",
        "labels": ["A", "B", "C"],
        "macro_f1": 1.0 if predictions == gold else 0.4,
        "contract_ok_rate": 1.0,
        "coverage": 1.0,
        "benign_false_positive_rate": 0.0,
        "evidence_support": {
            "capture_isolated": {"status": "unsupported"},
            "unseen_family_or_source": {"status": "unsupported"},
        },
        "predictions": [
            {"sample_id": f"s{index}", "gold": label, "predicted": predictions[index]}
            for index, label in enumerate(gold)
        ],
    }


def _baseline_report() -> dict:
    gold = ["A", "A", "B", "B", "C", "C"]
    inferred = ["A", "B", "B", "A", "C", "A"]
    return {
        "task_id": "task/v1",
        "baselines": {"flow_rule": {"macro_f1": 0.4}},
        "predictions": [
            {"sample_id": f"s{index}", "gold": label, "flow_rule": inferred[index]}
            for index, label in enumerate(gold)
        ],
    }


def _config() -> dict:
    return {
        "status": "approved_frozen",
        "task_id": "task/v1",
        "bootstrap_resamples": 200,
        "seed": 42,
        "thresholds": {
            "minimum_macro_f1": 0.9,
            "minimum_macro_f1_delta_vs_base": 0.5,
            "minimum_macro_f1_delta_vs_flow_rule": 0.5,
            "minimum_bootstrap_ci95_lower_vs_flow_rule": 0.0,
            "minimum_contract_ok_rate": 1.0,
            "minimum_coverage": 1.0,
            "maximum_benign_false_positive_rate": 0.01,
        },
        "unsupported_evidence": ["capture_isolated", "unseen_family_or_source"],
    }


def test_candidate_gate_passes_frozen_thresholds_and_paired_samples() -> None:
    gold = ["A", "A", "B", "B", "C", "C"]
    report = evaluate_gate(
        config=_config(),
        base_report=_model_report(["A", "B", "B", "A", "C", "A"]),
        adapter_report=_model_report(gold),
        baseline_report=_baseline_report(),
    )

    assert report["status"] == "passed"
    assert all(report["checks"].values())


def test_candidate_gate_rejects_unapproved_config() -> None:
    config = _config()
    config["status"] = "draft_not_executable"

    with pytest.raises(ValueError, match="not executable"):
        evaluate_gate(
            config=config,
            base_report=_model_report(["A"] * 6),
            adapter_report=_model_report(["A"] * 6),
            baseline_report=_baseline_report(),
        )


def test_candidate_gate_rejects_misaligned_sample_sets() -> None:
    adapter = _model_report(["A", "A", "B", "B", "C", "C"])
    adapter["predictions"][0]["sample_id"] = "different"

    with pytest.raises(ValueError, match="different sample sets"):
        evaluate_gate(
            config=_config(),
            base_report=_model_report(["A", "B", "B", "A", "C", "A"]),
            adapter_report=adapter,
            baseline_report=_baseline_report(),
        )


def test_candidate_gate_bootstrap_treats_abstention_as_uncovered_prediction() -> None:
    adapter = _model_report(["A", "A", "B", "B", "C", "C"])
    adapter["predictions"][0]["abstain"] = True
    adapter["macro_f1"] = 0.8
    config = _config()
    config["thresholds"]["minimum_macro_f1"] = 0.0
    config["thresholds"]["minimum_macro_f1_delta_vs_base"] = -1.0
    config["thresholds"]["minimum_macro_f1_delta_vs_flow_rule"] = -1.0
    config["thresholds"]["minimum_bootstrap_ci95_lower_vs_flow_rule"] = -1.0

    report = evaluate_gate(
        config=config,
        base_report=_model_report(["A", "B", "B", "A", "C", "A"]),
        adapter_report=adapter,
        baseline_report=_baseline_report(),
    )

    assert report["bootstrap_vs_flow_rule"]["observed_delta"] < 0.6
