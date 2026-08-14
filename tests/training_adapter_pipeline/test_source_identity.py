from pathlib import Path

from training.adapter_pipeline.source_identity import (
    source_artifact_hashes,
    source_identity_sha256,
)


def test_source_identity_is_deterministic_and_excludes_generated_assets() -> None:
    first = source_artifact_hashes(Path.cwd())
    second = source_artifact_hashes(Path.cwd())

    assert first == second
    assert source_identity_sha256(Path.cwd()) == source_identity_sha256(Path.cwd())
    assert "training/adapter_pipeline/trainer.py" in first
    assert "tanwei_traffic/schema.py" in first
    assert not any("/data/" in path or "/artifacts/" in path or "__pycache__" in path for path in first)
