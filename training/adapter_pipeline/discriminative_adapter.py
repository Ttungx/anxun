from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import platform
import time
from typing import Any

from training.adapter_pipeline.source_identity import source_identity_sha256
from training.adapter_pipeline.trainer import (
    EXPECTED_BASE_CONFIG_SHA256,
    LORA_TARGET_MODULES,
    TelemetryCallback,
    load_profile,
    select_rows_per_label,
    sha256_file,
    validate_package_versions,
)


ARTIFACT_METADATA = "classification_adapter.json"
POOLING_CONTRACT = "native-no-think-generation-prompt-last-non-padding-token/v1"


def validate_discriminative_profile(
    profile: dict[str, Any], *, allow_local_optimizer: bool
) -> None:
    if profile.get("objective") != "sequence_classification":
        raise ValueError("Discriminative profile objective must be sequence_classification")
    if str(profile.get("execution_status", "approved")).startswith("blocked"):
        raise ValueError(f"Training profile is not executable: {profile['execution_status']}")
    training = profile["training"]
    if training.get("pooling_contract") != POOLING_CONTRACT:
        raise ValueError(f"pooling_contract must be {POOLING_CONTRACT}")
    if int(training.get("num_labels", 0)) <= 1:
        raise ValueError("num_labels must be greater than one")
    if bool(training.get("packing", False)):
        raise ValueError("Discriminative adapter does not support packing")
    head_only_steps = int(training.get("head_only_steps", 0))
    max_steps = int(training.get("max_steps", -1))
    if not 0 <= head_only_steps < max_steps:
        raise ValueError("head_only_steps must be non-negative and less than max_steps")
    if float(training.get("head_learning_rate", 0.0)) <= 0:
        raise ValueError("head_learning_rate must be positive")
    environment = profile["environment"]
    if environment == "local_rtx4060":
        if not allow_local_optimizer:
            raise ValueError("Local optimizer smoke requires explicit --allow-local-optimizer")
        if int(training.get("max_steps", -1)) not in {1, 2}:
            raise ValueError("Local discriminative smoke is capped at 2 steps")
        if int(training["max_length"]) > 1024:
            raise ValueError("Local discriminative smoke max_length cannot exceed 1024")
        if int(training["per_device_train_batch_size"]) != 1:
            raise ValueError("Local discriminative smoke batch size must be 1")
    elif environment == "modelscope_a10_24gb":
        if int(training["max_length"]) > 2048:
            raise ValueError("A10 discriminative profile max_length cannot exceed 2048")
        if int(training["wall_clock_limit_seconds"]) > 14400:
            raise ValueError("A10 run wall-clock limit cannot exceed 4 hours")
        if not training.get("max_training_tokens"):
            raise ValueError("A10 runs require a hard training-token limit")
    else:
        raise ValueError(f"Unsupported training environment: {environment}")


def assert_trainable_parameter_boundary(names: list[str]) -> None:
    if not names:
        raise RuntimeError("Discriminative adapter has no trainable parameters")
    invalid = [name for name in names if "lora_" not in name and "modules_to_save" not in name]
    if invalid:
        raise RuntimeError(f"Unexpected trainable base parameters: {invalid[:5]}")
    if not any("lora_" in name for name in names):
        raise RuntimeError("LoRA parameters are not trainable")
    if not any("score.modules_to_save" in name for name in names):
        raise RuntimeError("Classification score head is not trainable through modules_to_save")


def validate_saved_classification_adapter(adapter_dir: Path) -> dict[str, Any]:
    from safetensors import safe_open

    config = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    if config.get("task_type") != "SEQ_CLS":
        raise RuntimeError("Saved adapter task_type is not SEQ_CLS")
    modules_to_save = {str(name) for name in config.get("modules_to_save") or []}
    if "score" not in modules_to_save:
        raise RuntimeError("Saved adapter config does not include the classification score head")
    with safe_open(adapter_dir / "adapter_model.safetensors", framework="pt") as handle:
        score_keys = sorted(key for key in handle.keys() if key.endswith("score.weight"))
    if not score_keys:
        raise RuntimeError("Saved adapter weights do not include score.weight")
    return {"task_type": "SEQ_CLS", "modules_to_save": sorted(modules_to_save), "score_keys": score_keys}


def _load_balanced_rows(path: Path, rows_per_label: int) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return select_rows_per_label(rows, rows_per_label)


def _tokenize_rows(
    rows: list[dict[str, Any]],
    *,
    tokenizer: Any,
    label_to_id: dict[str, int],
    max_length: int,
) -> list[dict[str, Any]]:
    encoded_rows: list[dict[str, Any]] = []
    for row in rows:
        encoded = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
            return_dict=True,
        )
        input_ids = list(encoded["input_ids"])
        if len(input_ids) > max_length:
            raise ValueError(
                f"Prompt exceeds discriminative max_length: {len(input_ids)} > {max_length}"
            )
        encoded_rows.append(
            {
                "input_ids": input_ids,
                "attention_mask": [1] * len(input_ids),
                "labels": label_to_id[str(row["source_label"])],
            }
        )
    return encoded_rows


def _artifact_metadata(
    *,
    profile_path: Path,
    task_path: Path,
    manifest_path: Path,
    model_path: Path,
    labels: list[str],
    task_id: str,
    head_bias: bool = False,
) -> dict[str, Any]:
    ontology_sha256 = hashlib.sha256(
        json.dumps(labels, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "tanwei-minicpm-discriminative-adapter/v1",
        "task_id": task_id,
        "labels": labels,
        "ontology_sha256": ontology_sha256,
        "pooling_contract": POOLING_CONTRACT,
        "profile_sha256": sha256_file(profile_path),
        "task_config_sha256": sha256_file(task_path),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "base_config_sha256": sha256_file(model_path / "config.json"),
        "training_source_identity_sha256": source_identity_sha256(),
        "lora_target_modules": sorted(LORA_TARGET_MODULES),
        "modules_to_save": ["score"],
        "head": {"architecture": "linear", "bias": head_bias},
    }


def configure_classification_head(model: Any, *, num_labels: int, bias: bool) -> None:
    import torch

    hidden_size = int(model.config.hidden_size)
    current = model.score
    replacement = torch.nn.Linear(hidden_size, num_labels, bias=bias)
    replacement.to(device=current.weight.device, dtype=current.weight.dtype)
    model.score = replacement


def run_discriminative_training(
    *,
    profile_path: Path,
    task_path: Path,
    prepared_dir: Path,
    model_path: Path,
    output_dir: Path,
    allow_local_optimizer: bool = False,
    resume_from_checkpoint: str | None = None,
    initial_adapter_path: Path | None = None,
) -> dict[str, Any]:
    import torch
    from datasets import Dataset
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainerCallback,
        TrainingArguments,
        set_seed,
    )

    profile = load_profile(profile_path)
    validate_discriminative_profile(profile, allow_local_optimizer=allow_local_optimizer)
    packages = validate_package_versions()
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is required for discriminative adapter training")
    gpu_name = torch.cuda.get_device_name(0)
    if profile["environment"] == "local_rtx4060" and "4060" not in gpu_name:
        raise RuntimeError(f"Expected RTX 4060 for local smoke, got {gpu_name}")
    if profile["environment"] == "modelscope_a10_24gb" and "A10" not in gpu_name:
        raise RuntimeError(f"Expected NVIDIA A10 for cloud training, got {gpu_name}")

    base_config_sha256 = sha256_file(model_path / "config.json")
    if base_config_sha256 != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError(
            f"Base config identity mismatch: expected {EXPECTED_BASE_CONFIG_SHA256}, got {base_config_sha256}"
        )
    task = json.loads(task_path.read_text(encoding="utf-8"))
    labels = [str(label) for label in task["labels"]]
    if task["task_id"] != profile["task_id"]:
        raise ValueError("Profile and task config task_id differ")
    training = profile["training"]
    if int(training["num_labels"]) != len(labels):
        raise ValueError("Profile num_labels does not match task ontology")
    label_to_id = {label: index for index, label in enumerate(labels)}
    rows = _load_balanced_rows(
        prepared_dir / "train.jsonl", int(profile.get("train_rows_per_label", -1))
    )
    validation_rows = _load_balanced_rows(
        prepared_dir / "validation.jsonl", int(profile.get("eval_rows_per_label", -1))
    )
    if profile["environment"] == "local_rtx4060" and len(rows) > 32:
        raise ValueError("Local optimizer smoke is capped at 32 prepared rows")

    set_seed(int(profile.get("seed", 42)))
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    max_length = int(training["max_length"])
    train_dataset = Dataset.from_list(
        _tokenize_rows(rows, tokenizer=tokenizer, label_to_id=label_to_id, max_length=max_length)
    )
    eval_dataset = Dataset.from_list(
        _tokenize_rows(
            validation_rows,
            tokenizer=tokenizer,
            label_to_id=label_to_id,
            max_length=max_length,
        )
    )

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    model = AutoModelForSequenceClassification.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        num_labels=len(labels),
        id2label={index: label for index, label in enumerate(labels)},
        label2id=label_to_id,
    )
    head_bias = False
    if initial_adapter_path is not None:
        initial_metadata = json.loads(
            (initial_adapter_path / ARTIFACT_METADATA).read_text(encoding="utf-8")
        )
        if initial_metadata["labels"] != labels or initial_metadata["task_id"] != task["task_id"]:
            raise RuntimeError("Initial adapter task ontology mismatch")
        head_bias = bool(initial_metadata.get("head", {}).get("bias", False))
        configure_classification_head(model, num_labels=len(labels), bias=head_bias)
    model.config.use_cache = False
    if training.get("gradient_checkpointing", True):
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    if initial_adapter_path is None:
        model = get_peft_model(
            model,
            LoraConfig(
                r=int(training["lora_r"]),
                lora_alpha=int(training["lora_alpha"]),
                lora_dropout=float(training["lora_dropout"]),
                bias="none",
                task_type=TaskType.SEQ_CLS,
                target_modules=LORA_TARGET_MODULES,
            ),
        )
    else:
        model = PeftModel.from_pretrained(model, initial_adapter_path, is_trainable=True)
    trainable_names = [name for name, parameter in model.named_parameters() if parameter.requires_grad]
    assert_trainable_parameter_boundary(trainable_names)
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    total = sum(parameter.numel() for parameter in model.parameters())

    lora_parameters = [
        parameter for name, parameter in model.named_parameters() if parameter.requires_grad and "lora_" in name
    ]
    head_parameters = [
        parameter
        for name, parameter in model.named_parameters()
        if parameter.requires_grad and "score.modules_to_save" in name
    ]
    lora_learning_rate = float(training["learning_rate"])
    head_learning_rate = float(training["head_learning_rate"])
    head_only_steps = int(training.get("head_only_steps", 0))
    joint_warmup_steps = int(training.get("joint_warmup_steps", 0))
    max_steps = int(training["max_steps"])
    optimizer = torch.optim.AdamW(
        [
            {"params": lora_parameters, "lr": lora_learning_rate},
            {"params": head_parameters, "lr": head_learning_rate},
        ],
        weight_decay=float(training.get("weight_decay", 0.001)),
        fused=True,
    )

    def lora_schedule(step: int) -> float:
        if step < head_only_steps:
            return 0.0
        joint_step = step - head_only_steps
        if joint_warmup_steps and joint_step < joint_warmup_steps:
            return joint_step / max(1, joint_warmup_steps)
        progress = (joint_step - joint_warmup_steps) / max(
            1, max_steps - head_only_steps - joint_warmup_steps
        )
        return 0.1 + 0.9 * 0.5 * (1.0 + math.cos(math.pi * min(1.0, progress)))

    def head_schedule(step: int) -> float:
        return 1.0 if step < head_only_steps else 0.1

    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lr_lambda=[lora_schedule, head_schedule],
    )

    telemetry = TelemetryCallback(
        wall_clock_limit_seconds=int(training["wall_clock_limit_seconds"]),
        max_training_tokens=training.get("max_training_tokens"),
    )

    class _Callback(TrainerCallback):
        def on_train_begin(self, args, state, control, **kwargs):
            return telemetry.on_train_begin(args, state, control, **kwargs)

        def on_log(self, args, state, control, logs=None, **kwargs):
            return telemetry.on_log(args, state, control, logs=logs, **kwargs)

        def on_step_end(self, args, state, control, **kwargs):
            return telemetry.on_step_end(args, state, control, **kwargs)

        def on_save(self, args, state, control, **kwargs):
            return telemetry.on_save(args, state, control, **kwargs)

    output_dir.mkdir(parents=True, exist_ok=True)
    args = TrainingArguments(
        output_dir=str(output_dir),
        max_steps=int(training["max_steps"]),
        per_device_train_batch_size=int(training["per_device_train_batch_size"]),
        gradient_accumulation_steps=int(training["gradient_accumulation_steps"]),
        learning_rate=lora_learning_rate,
        warmup_steps=0,
        lr_scheduler_type="constant",
        optim="adamw_torch_fused",
        bf16=True,
        tf32=True,
        gradient_checkpointing=bool(training.get("gradient_checkpointing", True)),
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=1,
        logging_first_step=True,
        eval_strategy="steps",
        eval_steps=int(training.get("eval_steps", 1)),
        per_device_eval_batch_size=int(training.get("per_device_eval_batch_size", 1)),
        save_strategy=str(training.get("save_strategy", "no")),
        save_steps=int(training.get("save_steps", 500)),
        save_total_limit=int(training.get("save_total_limit", 2)),
        report_to="none",
        dataloader_num_workers=0 if platform.system() == "Windows" else 2,
        remove_unused_columns=True,
        max_grad_norm=float(training.get("max_grad_norm", 0.0)),
        include_num_input_tokens_seen=True,
        seed=int(profile.get("seed", 42)),
        data_seed=int(profile.get("seed", 42)),
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=DataCollatorWithPadding(tokenizer=tokenizer, padding=True),
        processing_class=tokenizer,
        callbacks=[_Callback()],
        optimizers=(optimizer, scheduler),
    )
    result = trainer.train(resume_from_checkpoint=resume_from_checkpoint)
    adapter_dir = output_dir / "adapter_final"
    trainer.model.save_pretrained(adapter_dir, safe_serialization=True)
    metadata = _artifact_metadata(
        profile_path=profile_path,
        task_path=task_path,
        manifest_path=prepared_dir / "manifest.json",
        model_path=model_path,
        labels=labels,
        task_id=str(task["task_id"]),
        head_bias=head_bias,
    )
    (adapter_dir / ARTIFACT_METADATA).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    peak_vram_bytes = torch.cuda.max_memory_allocated()
    global_step = trainer.state.global_step
    del trainer, model
    torch.cuda.empty_cache()

    reload_base = AutoModelForSequenceClassification.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        num_labels=len(labels),
        id2label={index: label for index, label in enumerate(labels)},
        label2id=label_to_id,
    )
    configure_classification_head(reload_base, num_labels=len(labels), bias=head_bias)
    reloaded = PeftModel.from_pretrained(reload_base, adapter_dir, is_trainable=False).cuda().eval()
    probe = DataCollatorWithPadding(tokenizer=tokenizer, padding=True)([train_dataset[0]])
    probe = {key: value.cuda() for key, value in probe.items() if key != "labels"}
    with torch.inference_mode():
        reload_logits = reloaded(**probe, use_cache=False).logits
    if tuple(reload_logits.shape) != (1, len(labels)):
        raise RuntimeError(f"Unexpected reloaded classifier logits shape: {tuple(reload_logits.shape)}")
    if not bool(torch.isfinite(reload_logits).all()):
        raise RuntimeError("Reloaded discriminative adapter produced non-finite logits")
    saved_adapter = validate_saved_classification_adapter(adapter_dir)

    trainable_names_sha256 = hashlib.sha256(
        json.dumps(sorted(trainable_names), separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    report = {
        "schema_version": "tanwei-discriminative-training-run/v1",
        "profile": profile["profile"],
        "objective": profile["objective"],
        "environment": profile["environment"],
        "gpu": gpu_name,
        "peak_vram_bytes": peak_vram_bytes,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "train_rows": len(rows),
        "validation_rows": len(validation_rows),
        "global_step": global_step,
        "train_loss": result.training_loss,
        "trainable_parameters": trainable,
        "total_parameters": total,
        "trainable_parameter_name_count": len(trainable_names),
        "trainable_parameter_names_sha256": trainable_names_sha256,
        "trainable_groups": {
            "lora_tensor_count": sum("lora_" in name for name in trainable_names),
            "saved_head_tensor_count": sum("score.modules_to_save" in name for name in trainable_names),
        },
        "optimizer_schedule": {
            "head_only_steps": head_only_steps,
            "joint_warmup_steps": joint_warmup_steps,
            "lora_learning_rate": lora_learning_rate,
            "head_learning_rate": head_learning_rate,
            "joint_head_learning_rate": head_learning_rate * 0.1,
            "max_grad_norm": float(training.get("max_grad_norm", 0.0)),
        },
        "profile_sha256": sha256_file(profile_path),
        "task_config_sha256": sha256_file(task_path),
        "dataset_manifest_sha256": sha256_file(prepared_dir / "manifest.json"),
        "base_config_sha256": base_config_sha256,
        "training_source_identity_sha256": source_identity_sha256(),
        "packages": packages,
        "telemetry": telemetry.logs,
        "stop_reason": telemetry.stop_reason,
        "pooling_contract": POOLING_CONTRACT,
        "label_count": len(labels),
        "adapter_dir": str(adapter_dir),
        "adapter_config_sha256": sha256_file(adapter_dir / "adapter_config.json"),
        "adapter_weights_sha256": sha256_file(adapter_dir / "adapter_model.safetensors"),
        "artifact_metadata_sha256": sha256_file(adapter_dir / ARTIFACT_METADATA),
        "reload_logits_shape": list(reload_logits.shape),
        "reload_logits_finite": True,
        "saved_adapter": saved_adapter,
        "resume_from_checkpoint": resume_from_checkpoint,
        "initial_adapter_path": str(initial_adapter_path) if initial_adapter_path else None,
    }
    (output_dir / "run_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report
