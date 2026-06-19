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


def test_edge_training_workspace_is_not_ignored():
    assert not _ignored("training/train/edge_trafficllm_vllm/README.md")
    assert not _ignored("training/train/edge_trafficllm_vllm/configs/local_smoke.json")
