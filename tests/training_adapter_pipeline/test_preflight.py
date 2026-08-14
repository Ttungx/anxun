import pytest
import json
from pathlib import Path

from training.adapter_pipeline.scripts import preflight
from training.adapter_pipeline.scripts.preflight import validate_manifest_group_isolation


def test_preflight_accepts_three_way_zero_overlap() -> None:
    assert validate_manifest_group_isolation(
        {
            "group_overlap": {
                "train_validation": 0,
                "train_test": 0,
                "validation_test": 0,
            }
        }
    ) == {
        "train_validation": 0,
        "train_test": 0,
        "validation_test": 0,
    }


def test_preflight_rejects_missing_or_nonzero_three_way_overlap() -> None:
    with pytest.raises(RuntimeError, match="split group overlap"):
        validate_manifest_group_isolation(
            {
                "group_overlap": {
                    "train_validation": 0,
                    "train_test": 1,
                    "validation_test": 0,
                }
            }
        )
    with pytest.raises(RuntimeError, match="split group overlap"):
        validate_manifest_group_isolation({"group_overlap": {"train_test": 0}})


def test_preflight_calls_profile_gate_before_loading_artifacts(tmp_path: Path, monkeypatch) -> None:
    profile = tmp_path / "blocked.json"
    profile.write_text(
        json.dumps(
            {
                "profile": "blocked",
                "execution_status": "blocked_pending_gate",
                "environment": "modelscope_a10_24gb",
                "training": {},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        __import__("sys"),
        "argv",
        [
            "preflight.py",
            "--profile",
            str(profile),
            "--prepared-dir",
            str(tmp_path / "missing-data"),
            "--model-path",
            str(tmp_path / "missing-model"),
            "--report-file",
            str(tmp_path / "report.json"),
            "--quota-hours-remaining",
            "100",
        ],
    )

    with pytest.raises(ValueError, match="not executable"):
        preflight.main()
