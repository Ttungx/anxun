import json
from types import SimpleNamespace
import sys

import pytest

from training.adapter_pipeline.trainer import (
    LORA_TARGET_MODULES,
    build_label_focused_causal_lm_loss,
    compute_training_schedule,
    locate_weighted_label_tokens,
    load_profile,
    select_rows_per_label,
    validate_profile,
    TelemetryCallback,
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


def test_locate_weighted_label_tokens_requires_one_exact_allowed_span() -> None:
    assert locate_weighted_label_tokens(
        [-100, 10, 20, 21, 30],
        label_token_sequences=((20, 21), (40,)),
    ) == {2, 3}
    with pytest.raises(RuntimeError, match="exactly one"):
        locate_weighted_label_tokens(
            [-100, 10, 30],
            label_token_sequences=((20, 21), (40,)),
        )


def test_label_only_loss_ignores_json_boilerplate_tokens() -> None:
    torch = pytest.importorskip("torch")
    logits = torch.zeros((1, 5, 8), dtype=torch.float32, requires_grad=True)
    labels = torch.tensor([[-100, 1, 2, 3, 4]])
    loss_fn = build_label_focused_causal_lm_loss(
        label_token_sequences=((3,),),
        label_loss_mode="label_only",
        label_loss_weight=1.0,
    )

    loss = loss_fn(SimpleNamespace(logits=logits), labels)
    loss.backward()

    assert logits.grad[0, 2].abs().sum() > 0
    assert logits.grad[0, 0].abs().sum() == 0
    assert logits.grad[0, 1].abs().sum() == 0
    assert logits.grad[0, 3].abs().sum() == 0


def test_profile_rejects_weight_outside_weighted_mode() -> None:
    profile = load_profile(
        __import__("pathlib").Path("training/adapter_pipeline/configs/minicpm5_local_smoke.json")
    )
    profile["training"]["label_loss_mode"] = "label_only"
    profile["training"]["label_loss_weight"] = 8.0

    with pytest.raises(ValueError, match="only valid"):
        validate_profile(profile, allow_local_optimizer=True)
    with pytest.raises(RuntimeError, match="exactly one"):
        locate_weighted_label_tokens(
            [-100, 20, 21, 40],
            label_token_sequences=((20, 21), (40,)),
        )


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


def test_candidate_profile_remains_blocked_until_g1_and_evaluator_gate() -> None:
    profile = load_profile(
        __import__("pathlib").Path("training/adapter_pipeline/configs/minicpm5_a10_candidate.json")
    )

    with pytest.raises(ValueError, match="not executable"):
        validate_profile(profile, allow_local_optimizer=False)


def test_telemetry_records_token_throughput_and_global_step(monkeypatch) -> None:
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            max_memory_allocated=lambda: 1234,
        )
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    clock = iter([100.0, 102.0, 104.0])
    monkeypatch.setattr("training.adapter_pipeline.trainer.time.perf_counter", lambda: next(clock))
    callback = TelemetryCallback(wall_clock_limit_seconds=60)
    state = SimpleNamespace(global_step=0, num_input_tokens_seen=0)

    callback.on_train_begin(None, state, None)
    state.global_step = 5
    state.num_input_tokens_seen = 1000
    callback.on_log(None, state, None, logs={"loss": 1.0})
    state.global_step = 10
    state.num_input_tokens_seen = 3000
    callback.on_log(None, state, None, logs={"loss": 0.5})

    assert callback.logs[0]["tokens_per_second"] == 500.0
    assert callback.logs[1]["tokens_per_second"] == 750.0
    assert callback.logs[1]["interval_tokens_per_second"] == 1000.0
    assert callback.logs[1]["global_step"] == 10
