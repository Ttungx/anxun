from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import time
from typing import Any


LORA_TARGET_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]
EXPECTED_PACKAGE_VERSIONS = {
    "torch": "2.10.0+cu128",
    "transformers": "5.6.2",
    "peft": "0.18.1",
    "trl": "1.9.2",
    "datasets": "5.0.1",
    "accelerate": "1.14.0",
}
EXPECTED_BASE_CONFIG_SHA256 = "6a6509b646cb3169616c5ffc3196e7ccaf9d4d6bc17b266581d241a31c217714"
EXPECTED_BASE_IDENTITY_SHA256 = "9c300c9db248e53729701824ec8ba7cf805f999bb3f5451fdcec5622b8d69289"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_profile(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_profile_execution_status(profile: dict[str, Any]) -> None:
    if str(profile.get("execution_status", "approved")).startswith("blocked"):
        raise ValueError(
            f"Training profile is not executable: {profile['execution_status']}"
        )


def validate_profile(profile: dict[str, Any], *, allow_local_optimizer: bool) -> None:
    validate_profile_execution_status(profile)
    training = profile["training"]
    label_loss_mode = str(training.get("label_loss_mode", "assistant_all"))
    if label_loss_mode not in {"assistant_all", "label_weighted", "label_only"}:
        raise ValueError(
            "label_loss_mode must be assistant_all, label_weighted, or label_only"
        )
    label_loss_weight = float(training.get("label_loss_weight", 1.0))
    if not 1.0 <= label_loss_weight <= 16.0:
        raise ValueError("label_loss_weight must be between 1 and 16")
    if label_loss_mode == "label_weighted" and label_loss_weight <= 1.0:
        raise ValueError("label_weighted mode requires label_loss_weight > 1")
    if label_loss_mode != "label_weighted" and label_loss_weight != 1.0:
        raise ValueError("label_loss_weight is only valid for label_weighted mode")
    environment = profile["environment"]
    if environment == "local_rtx4060":
        if not allow_local_optimizer:
            raise ValueError("Local optimizer smoke requires explicit --allow-local-optimizer.")
        if int(training.get("max_steps", -1)) not in {1, 2}:
            raise ValueError("Local optimizer smoke is capped at 2 steps.")
        if int(training["max_length"]) > 1024:
            raise ValueError("Local optimizer smoke max_length cannot exceed 1024.")
        if int(training["per_device_train_batch_size"]) != 1:
            raise ValueError("Local optimizer smoke batch size must be 1.")
    elif environment != "modelscope_a10_24gb":
        raise ValueError(f"Unsupported training environment: {environment}")
    else:
        if int(training["max_length"]) > 2048:
            raise ValueError("A10 profile max_length cannot exceed the approved 2048-token cap.")
        if bool(training.get("packing", False)):
            raise ValueError("Packing remains disabled until an isolated pilot proves correctness.")
        if int(training["wall_clock_limit_seconds"]) > 14400:
            raise ValueError("A10 run wall-clock limit cannot exceed 4 hours.")
        if not training.get("max_training_tokens"):
            raise ValueError("A10 runs require a hard training-token limit.")


def _package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in ("torch", "transformers", "peft", "trl", "datasets", "accelerate"):
        versions[name] = importlib.metadata.version(name)
    return versions


def validate_package_versions() -> dict[str, str]:
    actual = _package_versions()
    mismatches = {
        name: {"expected": expected, "actual": actual.get(name)}
        for name, expected in EXPECTED_PACKAGE_VERSIONS.items()
        if actual.get(name) != expected
    }
    if mismatches:
        raise RuntimeError(f"Training package lock mismatch: {mismatches}")
    return actual


def select_rows_per_label(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if limit < 0:
        return rows
    selected: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for row in rows:
        label = str(row.get("source_label", ""))
        count = counts.get(label, 0)
        if count >= limit:
            continue
        counts[label] = count + 1
        selected.append(row)
    return selected


def locate_weighted_label_tokens(
    token_ids: list[int],
    *,
    label_token_sequences: tuple[tuple[int, ...], ...],
) -> set[int]:
    matches: list[set[int]] = []
    for sequence in label_token_sequences:
        for start in range(len(token_ids) - len(sequence) + 1):
            if tuple(token_ids[start : start + len(sequence)]) == sequence:
                matches.append(set(range(start, start + len(sequence))))
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one allowed raw_label token span in assistant labels, got {len(matches)}"
        )
    return matches[0]


def build_label_focused_causal_lm_loss(
    *,
    label_token_sequences: tuple[tuple[int, ...], ...],
    label_loss_mode: str,
    label_loss_weight: float,
):
    def compute_loss(outputs, labels, num_items_in_batch=None):
        del num_items_in_batch
        import torch
        import torch.nn.functional as functional

        shift_logits = outputs.logits[..., :-1, :].contiguous()
        shift_labels = labels[..., 1:].contiguous()
        token_loss = functional.cross_entropy(
            shift_logits.view(-1, shift_logits.size(-1)),
            shift_labels.view(-1),
            ignore_index=-100,
            reduction="none",
        ).view_as(shift_labels)
        valid = shift_labels.ne(-100)
        weights = (
            torch.zeros_like(token_loss)
            if label_loss_mode == "label_only"
            else torch.ones_like(token_loss)
        )
        for row_index, row in enumerate(shift_labels.detach().cpu().tolist()):
            positions = locate_weighted_label_tokens(
                row,
                label_token_sequences=label_token_sequences,
            )
            for position in positions:
                weights[row_index, position] = (
                    1.0 if label_loss_mode == "label_only" else label_loss_weight
                )
        weighted_valid = weights * valid
        return (token_loss * weighted_valid).sum() / weighted_valid.sum().clamp_min(1)

    return compute_loss


def compute_training_schedule(*, row_count: int, training: dict[str, Any]) -> tuple[int, int]:
    if row_count <= 0:
        raise ValueError("Training schedule requires at least one row")
    max_steps = int(training.get("max_steps", -1))
    if max_steps > 0:
        total_steps = max_steps
    else:
        batch_size = int(training["per_device_train_batch_size"])
        accumulation = int(training["gradient_accumulation_steps"])
        updates_per_epoch = math.ceil(row_count / (batch_size * accumulation))
        total_steps = math.ceil(updates_per_epoch * float(training.get("num_train_epochs", 1.0)))
    warmup_ratio = float(training.get("warmup_ratio", 0.0))
    warmup_steps = math.ceil(total_steps * warmup_ratio) if warmup_ratio > 0 else 0
    return total_steps, warmup_steps


@dataclass
class TelemetryCallback:
    wall_clock_limit_seconds: int
    max_training_tokens: int | None = None
    started_at: float = field(default=0.0, init=False)
    logs: list[dict[str, Any]] = field(default_factory=list, init=False)
    stop_reason: str | None = field(default=None, init=False)
    last_log_elapsed_seconds: float = field(default=0.0, init=False)
    last_input_tokens_seen: int = field(default=0, init=False)

    def on_train_begin(self, args, state, control, **kwargs):
        self.started_at = time.perf_counter()
        self.last_log_elapsed_seconds = 0.0
        self.last_input_tokens_seen = int(getattr(state, "num_input_tokens_seen", 0) or 0)
        return control

    def on_log(self, args, state, control, logs=None, **kwargs):
        import torch

        entry = dict(logs or {})
        elapsed = time.perf_counter() - self.started_at
        tokens_seen = int(getattr(state, "num_input_tokens_seen", 0) or 0)
        interval_seconds = elapsed - self.last_log_elapsed_seconds
        interval_tokens = tokens_seen - self.last_input_tokens_seen
        entry["global_step"] = int(getattr(state, "global_step", 0) or 0)
        entry["elapsed_seconds"] = round(elapsed, 3)
        entry["input_tokens_seen"] = tokens_seen
        entry["tokens_per_second"] = round(tokens_seen / elapsed, 3) if elapsed > 0 else 0.0
        entry["interval_tokens_per_second"] = (
            round(interval_tokens / interval_seconds, 3)
            if interval_seconds > 0 and interval_tokens >= 0
            else 0.0
        )
        entry["peak_vram_bytes"] = torch.cuda.max_memory_allocated() if torch.cuda.is_available() else 0
        self.logs.append(entry)
        self.last_log_elapsed_seconds = elapsed
        self.last_input_tokens_seen = tokens_seen
        return control

    def on_step_end(self, args, state, control, **kwargs):
        elapsed = time.perf_counter() - self.started_at
        if elapsed >= self.wall_clock_limit_seconds:
            self.stop_reason = "wall_clock_limit"
            control.should_training_stop = True
        tokens_seen = getattr(state, "num_input_tokens_seen", 0) or 0
        if self.max_training_tokens and tokens_seen >= self.max_training_tokens:
            self.stop_reason = "training_token_limit"
            control.should_training_stop = True
        return control

    def on_save(self, args, state, control, **kwargs):
        import torch

        self.logs.append(
            {
                "event": "checkpoint_saved",
                "global_step": state.global_step,
                "elapsed_seconds": round(time.perf_counter() - self.started_at, 3),
                "peak_vram_bytes": torch.cuda.max_memory_allocated() if torch.cuda.is_available() else 0,
            }
        )
        return control


def run_training(
    *,
    profile_path: Path,
    prepared_dir: Path,
    model_path: Path,
    output_dir: Path,
    allow_local_optimizer: bool = False,
    resume_from_checkpoint: str | None = None,
) -> dict[str, Any]:
    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, TrainerCallback, set_seed
    from trl import SFTConfig, SFTTrainer

    profile = load_profile(profile_path)
    validate_profile(profile, allow_local_optimizer=allow_local_optimizer)
    packages = validate_package_versions()
    actual_base_config_sha256 = sha256_file(model_path / "config.json")
    if actual_base_config_sha256 != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError(
            f"Base config identity mismatch: expected {EXPECTED_BASE_CONFIG_SHA256}, "
            f"got {actual_base_config_sha256}"
        )
    training = profile["training"]
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is required for optimizer validation.")
    gpu_name = torch.cuda.get_device_name(0)
    if profile["environment"] == "local_rtx4060" and "4060" not in gpu_name:
        raise RuntimeError(f"Expected RTX 4060 for local smoke, got {gpu_name}.")
    if profile["environment"] == "modelscope_a10_24gb" and "A10" not in gpu_name:
        raise RuntimeError(f"Expected NVIDIA A10 for cloud training, got {gpu_name}.")

    train_path = prepared_dir / "train.jsonl"
    manifest_path = prepared_dir / "manifest.json"
    rows = [json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = select_rows_per_label(rows, int(profile.get("train_rows_per_label", -1)))
    if not rows:
        raise ValueError("Prepared train dataset is empty.")
    if profile["environment"] == "local_rtx4060" and len(rows) > 32:
        raise ValueError("Local optimizer smoke is capped at 32 prepared rows.")
    dataset = Dataset.from_list([{"messages": row["messages"]} for row in rows])
    validation_path = prepared_dir / "validation.jsonl"
    validation_rows = []
    eval_dataset = None
    if validation_path.exists():
        validation_rows = [
            json.loads(line)
            for line in validation_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        validation_rows = select_rows_per_label(
            validation_rows,
            int(profile.get("eval_rows_per_label", -1)),
        )
        if validation_rows:
            eval_dataset = Dataset.from_list([{"messages": row["messages"]} for row in validation_rows])

    from training.adapter_pipeline.serializer import TRAIN_CHAT_TEMPLATE, TRAIN_CHAT_TEMPLATE_PATH
    from training.adapter_pipeline.source_identity import source_identity_sha256

    set_seed(int(profile.get("seed", 42)))
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.chat_template = TRAIN_CHAT_TEMPLATE
    mask_probe = tokenizer.apply_chat_template(
        rows[0]["messages"],
        tokenize=True,
        return_dict=True,
        return_assistant_tokens_mask=True,
    )
    if sum(mask_probe.get("assistant_masks", [])) <= 0:
        raise RuntimeError("Training chat template produced no assistant token mask.")
    label_loss_mode = str(training.get("label_loss_mode", "assistant_all"))
    label_loss_weight = float(training.get("label_loss_weight", 1.0))
    compute_loss_func = None
    if label_loss_mode != "assistant_all":
        allowed_labels = tuple(str(label) for label in rows[0].get("allowed_labels", ()))
        if not allowed_labels or any(tuple(row.get("allowed_labels", ())) != allowed_labels for row in rows):
            raise RuntimeError("Weighted label loss requires one stable allowed_labels ontology.")
        label_token_sequences = tuple(
            tuple(tokenizer(label, add_special_tokens=False).input_ids)
            for label in allowed_labels
        )
        if any(not sequence for sequence in label_token_sequences):
            raise RuntimeError("Weighted label loss found an empty label token sequence.")
        compute_loss_func = build_label_focused_causal_lm_loss(
            label_token_sequences=label_token_sequences,
            label_loss_mode=label_loss_mode,
            label_loss_weight=label_loss_weight,
        )

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
    )
    model.config.use_cache = False
    if training.get("gradient_checkpointing", True):
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()

    lora_config = LoraConfig(
        r=int(training["lora_r"]),
        lora_alpha=int(training["lora_alpha"]),
        lora_dropout=float(training["lora_dropout"]),
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=LORA_TARGET_MODULES,
    )
    model = get_peft_model(model, lora_config)
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    total = sum(parameter.numel() for parameter in model.parameters())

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

    max_steps = int(training.get("max_steps", -1))
    planned_total_steps, warmup_steps = compute_training_schedule(
        row_count=len(rows),
        training=training,
    )
    save_strategy = training.get("save_strategy", "steps" if max_steps > 0 else "steps")
    sft_config = SFTConfig(
        output_dir=str(output_dir),
        num_train_epochs=float(training.get("num_train_epochs", 1.0)),
        max_steps=max_steps,
        per_device_train_batch_size=int(training["per_device_train_batch_size"]),
        gradient_accumulation_steps=int(training["gradient_accumulation_steps"]),
        learning_rate=float(training["learning_rate"]),
        warmup_steps=warmup_steps,
        lr_scheduler_type="cosine",
        optim="adamw_torch_fused",
        bf16=True,
        tf32=True,
        loss_type="nll" if compute_loss_func is not None else "chunked_nll",
        max_length=int(training["max_length"]),
        packing=bool(training.get("packing", False)),
        assistant_only_loss=True,
        chat_template_path=str(TRAIN_CHAT_TEMPLATE_PATH),
        gradient_checkpointing=bool(training.get("gradient_checkpointing", True)),
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=int(training.get("logging_steps", 1)),
        logging_first_step=True,
        eval_strategy="steps" if eval_dataset is not None else "no",
        eval_steps=int(training.get("eval_steps", 1)),
        per_device_eval_batch_size=int(training.get("per_device_eval_batch_size", 1)),
        save_strategy=save_strategy,
        save_steps=int(training.get("save_steps", 500)),
        save_total_limit=int(training.get("save_total_limit", 2)),
        report_to="none",
        dataloader_num_workers=0 if platform.system() == "Windows" else 2,
        train_sampling_strategy=(
            "group_by_length" if bool(training.get("group_by_length", False)) else "random"
        ),
        remove_unused_columns=False,
        include_num_input_tokens_seen=True,
        seed=int(profile.get("seed", 42)),
        data_seed=int(profile.get("seed", 42)),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    trainer = SFTTrainer(
        model=model,
        args=sft_config,
        train_dataset=dataset,
        eval_dataset=eval_dataset,
        processing_class=tokenizer,
        callbacks=[_Callback()],
        compute_loss_func=compute_loss_func,
    )
    result = trainer.train(resume_from_checkpoint=resume_from_checkpoint)
    adapter_dir = output_dir / "adapter_final"
    trainer.model.save_pretrained(adapter_dir, safe_serialization=True)

    report = {
        "schema_version": "tanwei-training-run/v1",
        "profile": profile["profile"],
        "environment": profile["environment"],
        "gpu": gpu_name,
        "gpu_total_memory_bytes": torch.cuda.get_device_properties(0).total_memory,
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "train_rows": len(rows),
        "validation_rows": len(validation_rows),
        "global_step": trainer.state.global_step,
        "planned_total_steps": planned_total_steps,
        "warmup_steps": warmup_steps,
        "train_loss": result.training_loss,
        "label_loss_mode": label_loss_mode,
        "label_loss_weight": label_loss_weight,
        "trainable_parameters": trainable,
        "total_parameters": total,
        "profile_sha256": sha256_file(profile_path),
        "training_source_identity_sha256": source_identity_sha256(),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "base_config_sha256": actual_base_config_sha256,
        "packages": packages,
        "telemetry": telemetry.logs,
        "stop_reason": telemetry.stop_reason,
        "resume_from_checkpoint": resume_from_checkpoint,
        "resumed_from_global_step": (
            json.loads((Path(resume_from_checkpoint) / "trainer_state.json").read_text(encoding="utf-8"))[
                "global_step"
            ]
            if resume_from_checkpoint
            else None
        ),
        "adapter_dir": str(adapter_dir),
    }
    (output_dir / "run_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report
