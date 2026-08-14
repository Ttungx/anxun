from training.adapter_pipeline.scripts.evaluate_baselines import (
    baseline_predictions,
    evaluate_baselines,
    flow_rule_signature,
)


def _row(sample_id: str, label: str, *, payload: int) -> dict:
    return {
        "sample_id": sample_id,
        "source_label": label,
        "observation": {
            "flow_header": {
                "l4_protocol": "TCP",
                "packet_count": 2,
                "total_bytes": payload + 100,
                "duration_us": 1_000,
            },
            "packets": [
                {
                    "direction": "o2r",
                    "transport_payload_length": payload,
                    "tcp_flags": "AP",
                }
            ],
        },
    }


def test_flow_rule_uses_training_signature_and_majority_fallback() -> None:
    train = [
        _row("a1", "A", payload=10),
        _row("a2", "A", payload=10),
        _row("b1", "B", payload=1400),
    ]
    eval_rows = [
        _row("known", "B", payload=1400),
        _row("unknown", "A", payload=700),
    ]

    predictions = baseline_predictions(train, eval_rows)

    assert predictions["majority"] == ["A", "A"]
    assert predictions["flow_rule"] == ["B", "A"]
    assert flow_rule_signature(train[0]) != flow_rule_signature(train[2])


def test_baseline_report_uses_frozen_task_metrics() -> None:
    task = {
        "task_id": "task/v1",
        "labels": ["A", "B"],
        "benign_application_labels": ["A"],
    }
    report = evaluate_baselines(
        train_rows=[_row("a1", "A", payload=10), _row("b1", "B", payload=1400)],
        eval_rows=[_row("b2", "B", payload=1400)],
        task=task,
    )

    assert report["schema_version"] == "tanwei-deterministic-baselines/v1"
    assert report["baselines"]["flow_rule"]["accuracy"] == 1.0
    assert "confusion_matrix" in report["baselines"]["majority"]
