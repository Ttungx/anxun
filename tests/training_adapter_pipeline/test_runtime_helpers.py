from training.adapter_pipeline.evaluation import score_predictions
from training.adapter_pipeline.scripts.render_service_env import build_env_payload


def test_score_predictions_reports_contract_and_label_metrics() -> None:
    metrics = score_predictions(
        expected=["Malware", "Normal", "Exploit"],
        predicted=["Malware", "Suspicious", "Exploit"],
        contract_ok=[True, True, False],
    )

    assert metrics["total"] == 3
    assert metrics["contract_ok_rate"] == 2 / 3
    assert "macro_f1" in metrics


def test_render_service_env_builds_adapter_contract() -> None:
    env = build_env_payload("edge-traffic-v1", "/models/adapter/edge-traffic-v1")

    assert "ENABLE_ADAPTERS=true" in env
    assert "DEFAULT_ADAPTER=edge-traffic-v1" in env
