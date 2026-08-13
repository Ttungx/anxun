import pytest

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
