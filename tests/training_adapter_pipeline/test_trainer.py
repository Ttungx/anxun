import json

import pytest

from training.adapter_pipeline.trainer import (
    LORA_TARGET_MODULES,
    compute_training_schedule,
    load_profile,
    select_rows_per_label,
    validate_profile,
)


def test_lora_targets_match_minicpm5_official_recipe() -> None:
    assert LORA_TARGET_MODULES == [
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    ]


def test_local_optimizer_requires_explicit_bounded_authorization() -> None:
    profile = load_profile(
        __import__("pathlib").Path("training/adapter_pipeline/configs/minicpm5_local_smoke.json")
    )
    with pytest.raises(ValueError, match="explicit"):
        validate_profile(profile, allow_local_optimizer=False)
    validate_profile(profile, allow_local_optimizer=True)

    unbounded = json.loads(json.dumps(profile))
    unbounded["training"]["max_steps"] = 3
    with pytest.raises(ValueError, match="capped at 2"):
        validate_profile(unbounded, allow_local_optimizer=True)


def test_select_rows_per_label_is_bounded_and_stable() -> None:
    rows = [
        {"source_label": "A", "sample_id": "a1"},
        {"source_label": "B", "sample_id": "b1"},
        {"source_label": "A", "sample_id": "a2"},
        {"source_label": "B", "sample_id": "b2"},
    ]

    assert select_rows_per_label(rows, 1) == rows[:2]


def test_training_schedule_converts_ratio_to_integer_steps() -> None:
    assert compute_training_schedule(
        row_count=5120,
        training={
            "max_steps": 100,
            "per_device_train_batch_size": 8,
            "gradient_accumulation_steps": 2,
            "warmup_ratio": 0.03,
        },
    ) == (100, 3)
    assert compute_training_schedule(
        row_count=5120,
        training={
            "max_steps": -1,
            "num_train_epochs": 1.0,
            "per_device_train_batch_size": 8,
            "gradient_accumulation_steps": 2,
            "warmup_ratio": 0.03,
        },
    ) == (320, 10)
