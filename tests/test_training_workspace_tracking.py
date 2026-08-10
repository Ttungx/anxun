from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def _ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", path],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in {0, 1}:
        raise AssertionError(result.stderr.strip() or "git check-ignore failed")
    return result.returncode == 0


def test_adapter_pipeline_sources_are_not_ignored() -> None:
    assert not _ignored("training/README.md")
    assert not _ignored("training/adapter_pipeline/README.md")
    assert not _ignored("training/adapter_pipeline/configs/local_preflight.json")


def test_local_training_assets_and_generated_outputs_are_ignored() -> None:
    assert _ignored("training/MiniCPM5-1B/model-00000-of-00001.safetensors")
    assert _ignored("training/trafficllm_raw_data/TrafficLLM_Datasets/example.json")
    assert _ignored("training/adapter_pipeline/artifacts/checkpoint-1/adapter_model.safetensors")
