from pathlib import Path


def test_workspace_readme_mentions_local_workflow_and_matrix() -> None:
    text = Path("training/train/edge_trafficllm_vllm/README.md").read_text(encoding="utf-8")

    for required in [
        "prepare_edge_dataset.py",
        "train_edge_adapter.py",
        "evaluate_edge_adapter.py",
        "render_service_env.py",
        "baseline-0",
        "baseline-1",
        "opt-1",
        "opt-2",
    ]:
        assert required in text

    for required in [
        "## Local gate",
        "Malware",
        "Exploit",
        "C2",
        "Suspicious",
        "Normal",
        "Scan",
        "DDoS",
        "adapter",
        "offline report",
        "contract JSON",
        "TrafficTokenizer.parse_llm_response",
        "GuardrailPolicy.from_env()",
        "max_tokens=96",
    ]:
        assert required in text
