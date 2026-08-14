from __future__ import annotations

import pytest

from training.adapter_pipeline.discriminative_adapter import (
    POOLING_CONTRACT,
    assert_trainable_parameter_boundary,
    validate_saved_classification_adapter,
    validate_discriminative_profile,
)


def _profile() -> dict:
    return {
        "profile": "smoke",
        "execution_status": "approved_local_mechanics_only",
        "environment": "local_rtx4060",
        "objective": "sequence_classification",
        "training": {
            "num_labels": 20,
            "pooling_contract": POOLING_CONTRACT,
            "packing": False,
            "max_steps": 2,
            "head_learning_rate": 0.01,
            "head_only_steps": 1,
            "max_length": 1024,
            "per_device_train_batch_size": 1,
            "wall_clock_limit_seconds": 600,
        },
    }


def test_local_discriminative_profile_is_fail_closed() -> None:
    profile = _profile()
    with pytest.raises(ValueError, match="explicit"):
        validate_discriminative_profile(profile, allow_local_optimizer=False)
    validate_discriminative_profile(profile, allow_local_optimizer=True)

    profile["training"]["pooling_contract"] = "assistant-end"
    with pytest.raises(ValueError, match="pooling_contract"):
        validate_discriminative_profile(profile, allow_local_optimizer=True)


def test_trainable_boundary_requires_only_lora_and_saved_score_head() -> None:
    assert_trainable_parameter_boundary(
        [
            "base_model.model.model.layers.0.self_attn.q_proj.lora_A.default.weight",
            "base_model.model.score.modules_to_save.default.weight",
        ]
    )
    with pytest.raises(RuntimeError, match="Unexpected trainable base"):
        assert_trainable_parameter_boundary(
            [
                "base_model.model.model.embed_tokens.weight",
                "base_model.model.score.modules_to_save.default.weight",
            ]
        )
    with pytest.raises(RuntimeError, match="score head"):
        assert_trainable_parameter_boundary(
            ["base_model.model.model.layers.0.self_attn.q_proj.lora_A.default.weight"]
        )


def test_saved_adapter_requires_seq_cls_config_and_score_weight(tmp_path) -> None:
    pytest.importorskip("safetensors")
    import torch
    from safetensors.torch import save_file

    (tmp_path / "adapter_config.json").write_text(
        '{"task_type":"SEQ_CLS","modules_to_save":["classifier","score"]}\n',
        encoding="utf-8",
    )
    save_file({"base_model.model.score.weight": torch.zeros((2, 3))}, tmp_path / "adapter_model.safetensors")

    report = validate_saved_classification_adapter(tmp_path)

    assert report["task_type"] == "SEQ_CLS"
    assert report["score_keys"] == ["base_model.model.score.weight"]
