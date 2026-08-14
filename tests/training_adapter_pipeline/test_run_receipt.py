import json
from pathlib import Path

import pytest

from training.adapter_pipeline.scripts.validate_run_receipt import build_run_receipt


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _run_root(tmp_path: Path, *, resumed: bool = True) -> Path:
    root = tmp_path / "run"
    common_model_hash = "model-config"
    _write(
        root / "preflight.json",
        {
            "profile_sha256": "profile",
            "training_source_identity_sha256": "source",
            "dataset_manifest_sha256": "dataset",
            "model_config_sha256": common_model_hash,
            "base_identity_sha256": "base",
        },
    )
    _write(root / "base_evaluation.json", {"total": 16, "model_config_sha256": common_model_hash})
    _write(
        root / "run" / "run_report.json",
        {
            "profile": "pilot",
            "profile_sha256": "profile",
            "training_source_identity_sha256": "source",
            "dataset_manifest_sha256": "dataset",
            "base_config_sha256": common_model_hash,
            "global_step": 100,
            "planned_total_steps": 100,
            "resume_from_checkpoint": "checkpoint-50" if resumed else None,
            "resumed_from_global_step": 50 if resumed else None,
        },
    )
    _write(root / "evaluation.json", {"total": 16, "model_config_sha256": common_model_hash})
    _write(
        root / "adapter_validation.json",
        {
            "model_config_sha256": common_model_hash,
            "adapter_weights_sha256": "adapter",
            "logits_finite": True,
        },
    )
    return root


def test_run_receipt_binds_resume_and_all_artifact_hashes(tmp_path: Path) -> None:
    receipt = build_run_receipt(_run_root(tmp_path), require_resume=True)

    assert receipt["status"] == "passed"
    assert receipt["resumed_from_global_step"] == 50
    assert all(receipt["checks"].values())


def test_run_receipt_rejects_missing_resume_evidence(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="resume_recorded"):
        build_run_receipt(_run_root(tmp_path, resumed=False), require_resume=True)
