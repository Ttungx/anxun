from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import time
from typing import Any


DEFAULT_SYSTEM_PROMPT = (
    "You are a senior network traffic analyst. "
    "Return precise, evidence-driven traffic judgments."
)

VISION_EXCLUDE_PREFIXES = (
    "visual",
    "vision",
    "vision_tower",
    "model.visual",
    "model.vision",
)

LINEAR_EXCLUDE_SUFFIXES = (
    "lm_head",
    "embed_tokens",
    "tok_embeddings",
    "output_layer",
)


def _log(message: str) -> None:
    print(f"[train_qwen_lora] {message}", flush=True)


def _format_bytes(byte_count: int) -> str:
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    value = float(byte_count)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024
    return f"{byte_count}B"


def _count_trainable_parameters(model: Any) -> tuple[int, int]:
    total_params = 0
    trainable_params = 0
    for parameter in model.parameters():
        count = int(parameter.numel())
        total_params += count
        if parameter.requires_grad:
            trainable_params += count
    return trainable_params, total_params


def _build_cache_key(
    *,
    path: Path,
    model_path: str,
    max_length: int,
    system_prompt: str,
    tokenizer: Any,
) -> str:
    tokenizer_signature = {
        "tokenizer_class": type(tokenizer).__name__,
        "tokenizer_name_or_path": getattr(tokenizer, "name_or_path", ""),
        "chat_template": getattr(tokenizer, "chat_template", None),
        "special_tokens_map": getattr(tokenizer, "special_tokens_map", {}),
        "vocab_size": getattr(tokenizer, "vocab_size", None),
        "added_vocab_size": len(tokenizer.get_added_vocab()) if hasattr(tokenizer, "get_added_vocab") else None,
    }
    payload = {
        "path": str(path.resolve()),
        "size": path.stat().st_size,
        "mtime_ns": path.stat().st_mtime_ns,
        "model_path": model_path,
        "max_length": max_length,
        "system_prompt": system_prompt,
        "tokenizer_signature": tokenizer_signature,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return digest[:16]


def _resolve_dataset_cache_dir(*, dataset_path: Path, model_path: str, max_length: int) -> Path:
    model_name = Path(model_path).name.replace("/", "_")
    return dataset_path.parent / ".tokenized_cache" / model_name / f"maxlen_{max_length}"


def _remove_cache_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def _log_runtime_summary(args: argparse.Namespace) -> None:
    import datasets
    import peft
    import torch
    import transformers
    import trl

    _log(
        (
            f"runtime: python={platform.python_version()} executable={sys.executable} "
            f"platform={platform.platform()}"
        )
    )
    _log(
        (
            f"packages: torch={torch.__version__} transformers={transformers.__version__} "
            f"peft={peft.__version__} datasets={datasets.__version__} trl={trl.__version__}"
        )
    )
    _log(
        (
            f"paths: model_path={args.model_path} train_file={args.train_file} "
            f"validation_file={args.validation_file or '<none>'} output_dir={args.output_dir}"
        )
    )
    if torch.cuda.is_available():
        device_name = torch.cuda.get_device_name(0)
        capability = torch.cuda.get_device_capability(0)
        total_memory = torch.cuda.get_device_properties(0).total_memory
        _log(
            (
                f"cuda: available=True device_count={torch.cuda.device_count()} "
                f"device0={device_name} capability={capability[0]}.{capability[1]} "
                f"total_memory={_format_bytes(int(total_memory))}"
            )
        )
    else:
        _log("cuda: available=False; training will stay on CPU unless runtime changes")


def _log_file_summary(label: str, path: Path) -> None:
    if not path.exists():
        _log(f"{label}: missing path {path}")
        return

    file_size = _format_bytes(path.stat().st_size)
    try:
        line_count = sum(1 for _ in path.open("r", encoding="utf-8"))
    except OSError as exc:
        _log(f"{label}: path={path} size={file_size} line_count_error={exc}")
        return
    _log(f"{label}: path={path} size={file_size} lines={line_count}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="LoRA fine-tuning for new_tun.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--train-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--validation-file", default="")
    parser.add_argument("--adapter-path", default="")
    parser.add_argument("--task-code", default="")
    parser.add_argument("--task-name", default="")
    parser.add_argument("--max-length", type=int, default=1536)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--num-train-epochs", type=float, default=1.0)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=0.0)
    parser.add_argument("--warmup-ratio", type=float, default=0.03)
    parser.add_argument("--lr-scheduler-type", default="cosine")
    parser.add_argument("--per-device-train-batch-size", type=int, default=1)
    parser.add_argument("--per-device-eval-batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation-steps", type=int, default=1)
    parser.add_argument("--logging-steps", type=int, default=10)
    parser.add_argument("--save-steps", type=int, default=100)
    parser.add_argument("--eval-steps", type=int, default=100)
    parser.add_argument("--save-total-limit", type=int, default=2)
    parser.add_argument("--validation-ratio", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--target-modules", nargs="*", default=[])
    parser.add_argument("--system-prompt", default=DEFAULT_SYSTEM_PROMPT)
    parser.add_argument(
        "--gradient-checkpointing",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--force-bf16",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument(
        "--force-fp16",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    parser.add_argument("--resume-from-checkpoint", default="")
    return parser.parse_args()


def normalize_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                value = str(item.get("text", "")).strip()
                if value:
                    text_parts.append(value)
        if text_parts:
            return "\n".join(text_parts)
    return json.dumps(content, ensure_ascii=False, indent=2, sort_keys=True)


def validate_messages(messages: list[dict[str, Any]], system_prompt: str) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for message in messages:
        role = str(message["role"]).strip()
        content = normalize_content(message["content"])
        if not content:
            raise ValueError("Encountered an empty message.")
        normalized.append({"role": role, "content": content})
    if not normalized:
        raise ValueError("Message list cannot be empty.")
    if normalized[0]["role"] != "system":
        normalized.insert(0, {"role": "system", "content": system_prompt})
    if normalized[-1]["role"] != "assistant":
        raise ValueError("The last message must be the assistant answer.")
    return normalized


def load_records(path: Path | str) -> list[dict[str, Any]]:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8").strip()
    if not text:
        return []

    if text[0] == "[":
        payload = json.loads(text)
        if not isinstance(payload, list):
            raise ValueError(f"{file_path} must contain a JSON list when using array mode.")
        return payload

    if text[0] == "{":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) == 1:
            payload = json.loads(lines[0])
            if isinstance(payload, list):
                return payload
            if isinstance(payload, dict):
                return [payload]
            raise ValueError(f"Unsupported JSON payload in {file_path}.")
        return [json.loads(line) for line in lines]

    raise ValueError(f"Unsupported dataset format: {file_path}")


def _count_nonempty_lines(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def iter_records(path: Path | str) -> Any:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        first_nonempty = ""
        for line in handle:
            stripped = line.strip()
            if stripped:
                first_nonempty = stripped
                break

    if not first_nonempty:
        return

    if first_nonempty[0] == "{":
        with file_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if stripped:
                    yield json.loads(stripped)
        return

    for record in load_records(file_path):
        yield record


def normalize_record(record: dict[str, Any], system_prompt: str) -> dict[str, Any]:
    if "messages" in record:
        return {"messages": validate_messages(record["messages"], system_prompt)}
    if "instruction" in record and "output" in record:
        user_text = str(record["instruction"]).strip()
        input_text = str(record.get("input", "")).strip()
        if input_text:
            user_text = f"{user_text}\n\nContext:\n{input_text}"
        messages = [
            {"role": "system", "content": record.get("system") or system_prompt},
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": record["output"]},
        ]
        return {"messages": validate_messages(messages, system_prompt)}
    raise ValueError("Each record must contain either messages or instruction/output.")


def choose_dtype(args: argparse.Namespace) -> tuple[Any, bool, bool]:
    import torch

    if args.force_bf16:
        return torch.bfloat16, True, False
    if args.force_fp16:
        return torch.float16, False, True
    if torch.cuda.is_available():
        if torch.cuda.is_bf16_supported():
            return torch.bfloat16, True, False
        return torch.float16, False, True
    return torch.float32, False, False


def encode_text(tokenizer: Any, text: str) -> list[int]:
    return tokenizer.encode(text, add_special_tokens=False)


def tokenize_messages(messages: list[dict[str, str]], tokenizer: Any, max_length: int) -> dict[str, Any] | None:
    prompt_text = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    full_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    prompt_ids = encode_text(tokenizer, prompt_text)
    full_ids = encode_text(tokenizer, full_text)

    if full_ids[: len(prompt_ids)] != prompt_ids:
        raise ValueError("Chat template prefix mismatch; unable to mask assistant tokens safely.")

    start_index = max(0, len(full_ids) - max_length)
    input_ids = full_ids[start_index:]
    labels = input_ids.copy()
    attention_mask = [1] * len(input_ids)

    prompt_cutoff = max(0, len(prompt_ids) - start_index)
    for index in range(min(prompt_cutoff, len(labels))):
        labels[index] = -100

    if all(value == -100 for value in labels):
        return None

    return {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
        "labels": labels,
        "sequence_length": len(input_ids),
    }


def build_dataset(
    path: Path,
    tokenizer: Any,
    max_length: int,
    system_prompt: str,
    *,
    model_path: str,
) -> tuple[Any, dict[str, Any]]:
    from datasets import Dataset
    from datasets import load_from_disk

    start_time = time.perf_counter()
    try:
        total_records = _count_nonempty_lines(path)
    except OSError:
        raw_records = load_records(path)
        total_records = len(raw_records)
    file_size = _format_bytes(path.stat().st_size)
    cache_root = _resolve_dataset_cache_dir(dataset_path=path, model_path=model_path, max_length=max_length)
    cache_key = _build_cache_key(
        path=path,
        model_path=model_path,
        max_length=max_length,
        system_prompt=system_prompt,
        tokenizer=tokenizer,
    )
    cache_dir = cache_root / f"{path.stem}-{cache_key}"

    if cache_dir.exists():
        _log(f"loading cached dataset from {cache_dir}")
        try:
            dataset = load_from_disk(str(cache_dir))
            stats_path = cache_dir / "stats.json"
            stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {
                "raw_rows": total_records,
                "kept_rows": len(dataset),
                "dropped_rows": max(0, total_records - len(dataset)),
                "elapsed_seconds": 0.0,
                "rows_per_second": 0.0,
                "min_sequence_length": 0,
                "avg_sequence_length": 0.0,
                "max_sequence_length": 0,
                "cache_hit": True,
                "cache_dir": str(cache_dir),
            }
            stats["cache_hit"] = True
            stats["cache_dir"] = str(cache_dir)
            _log(
                (
                    f"loaded cached dataset {path.name}: rows={len(dataset)} cache_dir={cache_dir}"
                )
            )
            return dataset, stats
        except Exception as exc:
            _log(f"cached dataset at {cache_dir} is invalid ({exc}); removing and rebuilding")
            _remove_cache_dir(cache_dir)

    _log(
        f"building dataset from {path} (raw_rows={total_records}, file_size={file_size})"
    )

    stats: dict[str, Any] = {
        "raw_rows": total_records,
        "kept_rows": 0,
        "dropped_rows": 0,
        "elapsed_seconds": 0.0,
        "rows_per_second": 0.0,
        "min_sequence_length": 0,
        "avg_sequence_length": 0.0,
        "max_sequence_length": 0,
        "cache_hit": False,
        "cache_dir": str(cache_dir),
    }
    total_sequence_length = 0

    def row_generator() -> Any:
        nonlocal total_sequence_length
        for index, raw_record in enumerate(iter_records(path), start=1):
            normalized = normalize_record(raw_record, system_prompt)
            row = tokenize_messages(normalized["messages"], tokenizer, max_length)
            if row is None:
                stats["dropped_rows"] += 1
            else:
                sequence_length = int(row["sequence_length"])
                stats["kept_rows"] += 1
                total_sequence_length += sequence_length
                if stats["min_sequence_length"] == 0 or sequence_length < stats["min_sequence_length"]:
                    stats["min_sequence_length"] = sequence_length
                if sequence_length > stats["max_sequence_length"]:
                    stats["max_sequence_length"] = sequence_length
                yield row

            if index == total_records or index % 1000 == 0:
                elapsed_seconds = time.perf_counter() - start_time
                rows_per_second = index / elapsed_seconds if elapsed_seconds > 0 else 0.0
                _log(
                    (
                        f"tokenized {index}/{total_records} rows from {path.name} "
                        f"(kept={stats['kept_rows']}, dropped={stats['dropped_rows']}, "
                        f"elapsed={elapsed_seconds:.1f}s, rows_per_sec={rows_per_second:.1f})"
                    )
                )

    dataset = Dataset.from_generator(row_generator)
    elapsed_seconds = time.perf_counter() - start_time
    kept_rows = int(stats["kept_rows"])
    stats["elapsed_seconds"] = elapsed_seconds
    stats["rows_per_second"] = (total_records / elapsed_seconds) if elapsed_seconds > 0 else 0.0
    stats["avg_sequence_length"] = (total_sequence_length / kept_rows) if kept_rows else 0.0
    _log(
        (
            f"finished dataset {path.name}: raw={stats['raw_rows']} kept={stats['kept_rows']} "
            f"dropped={stats['dropped_rows']} elapsed={stats['elapsed_seconds']:.1f}s "
            f"rows_per_sec={stats['rows_per_second']:.1f} seq_len[min/avg/max]="
            f"{stats['min_sequence_length']}/{stats['avg_sequence_length']:.1f}/{stats['max_sequence_length']}"
        )
    )
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    temp_cache_dir = cache_dir.parent / f".{cache_dir.name}.tmp-{int(time.time())}-{os.getpid()}"
    _remove_cache_dir(temp_cache_dir)
    _log(f"saving tokenized dataset cache to temporary path {temp_cache_dir}")
    dataset.save_to_disk(str(temp_cache_dir))
    (temp_cache_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _remove_cache_dir(cache_dir)
    temp_cache_dir.rename(cache_dir)
    _log(f"saved tokenized dataset cache to {cache_dir}")
    return dataset, stats


def build_training_args_kwargs(
    *,
    base_kwargs: dict[str, Any],
    has_eval_dataset: bool,
    accepted_params: set[str],
) -> dict[str, Any]:
    kwargs = dict(base_kwargs)
    strategy_value = "steps" if has_eval_dataset else "no"
    if "eval_strategy" in accepted_params:
        kwargs["eval_strategy"] = strategy_value
    elif "evaluation_strategy" in accepted_params:
        kwargs["evaluation_strategy"] = strategy_value
    return kwargs


def synchronize_resume_checkpoint_state(
    *,
    resume_from_checkpoint: str,
    logging_steps: int,
    save_steps: int,
    eval_steps: int | None,
    has_eval_dataset: bool,
    max_steps: int,
    num_train_epochs: float,
) -> None:
    checkpoint_dir = Path(resume_from_checkpoint)
    trainer_state_path = checkpoint_dir / "trainer_state.json"
    if not resume_from_checkpoint or not trainer_state_path.exists():
        return

    payload = json.loads(trainer_state_path.read_text(encoding="utf-8"))
    updates: dict[str, Any] = {
        "logging_steps": logging_steps,
        "save_steps": save_steps,
        "max_steps": max_steps,
        "num_train_epochs": num_train_epochs,
    }
    updates["eval_steps"] = eval_steps if has_eval_dataset else None

    changed_fields: list[str] = []
    for field, value in updates.items():
        if payload.get(field) != value:
            payload[field] = value
            changed_fields.append(field)

    if not changed_fields:
        return

    trainer_state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _log(
        (
            f"synchronized checkpoint trainer_state.json at {trainer_state_path} "
            f"(updated_fields={','.join(changed_fields)})"
        )
    )


def build_trainer_init_kwargs(
    *,
    base_kwargs: dict[str, Any],
    tokenizer: Any,
    accepted_params: set[str],
) -> dict[str, Any]:
    kwargs = dict(base_kwargs)
    if "processing_class" in accepted_params:
        kwargs["processing_class"] = tokenizer
    elif "tokenizer" in accepted_params:
        kwargs["tokenizer"] = tokenizer
    return kwargs


def build_data_collator(tokenizer: Any) -> Any:
    try:
        import torch
    except ModuleNotFoundError:
        torch = None

    pad_token_id = tokenizer.pad_token_id
    if pad_token_id is None:
        raise ValueError("Tokenizer must define pad_token_id before building the data collator.")

    def collate_fn(features: list[dict[str, Any]]) -> dict[str, Any]:
        if not features:
            return {}

        max_length = max(len(feature["input_ids"]) for feature in features)

        input_ids: list[list[int]] = []
        attention_mask: list[list[int]] = []
        labels: list[list[int]] = []

        for feature in features:
            row_input_ids = list(feature["input_ids"])
            row_attention_mask = list(feature["attention_mask"])
            row_labels = list(feature["labels"])

            pad_width = max_length - len(row_input_ids)
            if pad_width < 0:
                raise ValueError("Encountered a feature longer than the computed batch max length.")

            if tokenizer.padding_side == "left":
                input_ids.append(([pad_token_id] * pad_width) + row_input_ids)
                attention_mask.append(([0] * pad_width) + row_attention_mask)
                labels.append(([-100] * pad_width) + row_labels)
            else:
                input_ids.append(row_input_ids + ([pad_token_id] * pad_width))
                attention_mask.append(row_attention_mask + ([0] * pad_width))
                labels.append(row_labels + ([-100] * pad_width))

        if torch is not None:
            return {
                "input_ids": torch.tensor(input_ids, dtype=torch.long),
                "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
                "labels": torch.tensor(labels, dtype=torch.long),
            }
        return {
            "input_ids": _ListTensor(input_ids),
            "attention_mask": _ListTensor(attention_mask),
            "labels": _ListTensor(labels),
        }

    return collate_fn


class _ListTensor:
    def __init__(self, rows: list[list[int]]) -> None:
        self._rows = rows
        width = len(rows[0]) if rows else 0
        self.shape = (len(rows), width)

    def tolist(self) -> list[list[int]]:
        return [list(row) for row in self._rows]


def _iter_target_module_names(model: Any) -> list[str]:
    import torch

    target_modules: set[str] = set()
    for name, module in model.named_modules():
        if not isinstance(module, torch.nn.Linear):
            continue
        if any(name.startswith(prefix) for prefix in VISION_EXCLUDE_PREFIXES):
            continue
        if any(name.endswith(suffix) for suffix in LINEAR_EXCLUDE_SUFFIXES):
            continue
        target_modules.add(name.split(".")[-1])
    return sorted(target_modules)


def load_tokenizer_and_model(args: argparse.Namespace) -> tuple[Any, Any, bool, bool]:
    from transformers import AutoModelForCausalLM, AutoModelForImageTextToText, AutoTokenizer

    dtype, bf16, fp16 = choose_dtype(args)
    _log(
        (
            f"loading tokenizer from {args.model_path} "
            f"(bf16={bf16}, fp16={fp16}, gradient_checkpointing={args.gradient_checkpointing})"
        )
    )
    tokenizer = AutoTokenizer.from_pretrained(args.model_path, trust_remote_code=True)
    if tokenizer.pad_token is None and tokenizer.eos_token is not None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"

    common_kwargs = {
        "pretrained_model_name_or_path": args.model_path,
        "trust_remote_code": True,
        "torch_dtype": dtype,
        "low_cpu_mem_usage": True,
    }

    _log(f"loading base model from {args.model_path}")
    try:
        model = AutoModelForImageTextToText.from_pretrained(**common_kwargs)
        _log(
            f"loaded model class {type(model).__name__} via AutoModelForImageTextToText"
        )
    except Exception:
        model = AutoModelForCausalLM.from_pretrained(**common_kwargs)
        _log(
            f"loaded model class {type(model).__name__} via AutoModelForCausalLM"
        )

    return tokenizer, model, bf16, fp16


def build_peft_model(args: argparse.Namespace, model: Any) -> Any:
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model

    if args.adapter_path:
        _log(f"loading trainable adapter from {args.adapter_path}")
        peft_model = PeftModel.from_pretrained(model, args.adapter_path, is_trainable=True)
        trainable_params, total_params = _count_trainable_parameters(peft_model)
        trainable_ratio = (trainable_params / total_params) if total_params else 0.0
        _log(
            (
                f"adapter attached: trainable_params={trainable_params:,} "
                f"total_params={total_params:,} trainable_ratio={trainable_ratio:.6f}"
            )
        )
        return peft_model

    target_modules = args.target_modules or _iter_target_module_names(model)
    if not target_modules:
        raise ValueError("Unable to detect LoRA target modules for the selected model.")

    lora_config = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        target_modules=target_modules,
    )
    _log(
        (
            f"creating new LoRA adapter: r={args.lora_r} alpha={args.lora_alpha} "
            f"dropout={args.lora_dropout} target_modules={','.join(target_modules)}"
        )
    )
    peft_model = get_peft_model(model, lora_config)
    trainable_params, total_params = _count_trainable_parameters(peft_model)
    trainable_ratio = (trainable_params / total_params) if total_params else 0.0
    _log(
        (
            f"adapter created: trainable_params={trainable_params:,} "
            f"total_params={total_params:,} trainable_ratio={trainable_ratio:.6f}"
        )
    )
    return peft_model


def main() -> None:
    from transformers import Trainer, TrainingArguments, set_seed

    start_time = time.perf_counter()
    args = parse_args()
    set_seed(args.seed)

    _log("starting run")
    _log_runtime_summary(args)
    _log_file_summary("train_file", Path(args.train_file))
    if args.validation_file:
        _log_file_summary("validation_file", Path(args.validation_file))
    _log(
        (
            f"train_config: max_length={args.max_length} max_steps={args.max_steps} "
            f"num_train_epochs={args.num_train_epochs} learning_rate={args.learning_rate} "
            f"weight_decay={args.weight_decay} warmup_ratio={args.warmup_ratio} "
            f"lr_scheduler_type={args.lr_scheduler_type} train_batch_size={args.per_device_train_batch_size} "
            f"eval_batch_size={args.per_device_eval_batch_size} grad_accum={args.gradient_accumulation_steps} "
            f"logging_steps={args.logging_steps} save_steps={args.save_steps} eval_steps={args.eval_steps} "
            f"save_total_limit={args.save_total_limit} seed={args.seed} "
            f"resume_from_checkpoint={args.resume_from_checkpoint or '<none>'}"
        )
    )
    tokenizer, model, bf16, fp16 = load_tokenizer_and_model(args)
    model = build_peft_model(args, model)
    _log("adapter/model ready")

    if args.gradient_checkpointing and hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()
        _log("gradient checkpointing enabled")
    else:
        _log("gradient checkpointing disabled")

    train_dataset, train_stats = build_dataset(
        Path(args.train_file),
        tokenizer,
        args.max_length,
        args.system_prompt,
        model_path=args.model_path,
    )
    eval_dataset = None
    eval_stats = None
    if args.validation_file:
        eval_dataset, eval_stats = build_dataset(
            Path(args.validation_file),
            tokenizer,
            args.max_length,
            args.system_prompt,
            model_path=args.model_path,
        )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    training_args_kwargs = build_training_args_kwargs(
        base_kwargs={
            "output_dir": str(output_dir),
            "learning_rate": args.learning_rate,
            "weight_decay": args.weight_decay,
            "warmup_ratio": args.warmup_ratio,
            "lr_scheduler_type": args.lr_scheduler_type,
            "per_device_train_batch_size": args.per_device_train_batch_size,
            "per_device_eval_batch_size": args.per_device_eval_batch_size,
            "gradient_accumulation_steps": args.gradient_accumulation_steps,
            "logging_steps": args.logging_steps,
            "save_steps": args.save_steps,
            "eval_steps": args.eval_steps if eval_dataset is not None else None,
            "save_total_limit": args.save_total_limit,
            "num_train_epochs": args.num_train_epochs,
            "max_steps": args.max_steps,
            "bf16": bf16,
            "fp16": fp16,
            "report_to": [],
            "remove_unused_columns": False,
        },
        has_eval_dataset=eval_dataset is not None,
        accepted_params=set(inspect.signature(TrainingArguments.__init__).parameters),
    )
    synchronize_resume_checkpoint_state(
        resume_from_checkpoint=args.resume_from_checkpoint,
        logging_steps=args.logging_steps,
        save_steps=args.save_steps,
        eval_steps=args.eval_steps if eval_dataset is not None else None,
        has_eval_dataset=eval_dataset is not None,
        max_steps=args.max_steps,
        num_train_epochs=args.num_train_epochs,
    )
    training_args = TrainingArguments(**training_args_kwargs)
    trainer_kwargs = build_trainer_init_kwargs(
        base_kwargs={
            "model": model,
            "args": training_args,
            "train_dataset": train_dataset,
            "eval_dataset": eval_dataset,
            "data_collator": build_data_collator(tokenizer),
        },
        tokenizer=tokenizer,
        accepted_params=set(inspect.signature(Trainer.__init__).parameters),
    )
    eval_min = eval_stats["min_sequence_length"] if eval_stats else 0
    eval_avg = eval_stats["avg_sequence_length"] if eval_stats else 0.0
    eval_max = eval_stats["max_sequence_length"] if eval_stats else 0
    eval_dropped = eval_stats["dropped_rows"] if eval_stats else 0
    _log(
        (
            f"trainer ready (train_rows={len(train_dataset)}, "
            f"eval_rows={len(eval_dataset) if eval_dataset is not None else 0}, output_dir={output_dir})"
        )
    )
    _log(
        (
            f"dataset_stats: train_seq_len[min/avg/max]="
            f"{train_stats['min_sequence_length']}/{train_stats['avg_sequence_length']:.1f}/{train_stats['max_sequence_length']} "
            f"train_dropped={train_stats['dropped_rows']} train_cache_hit={train_stats['cache_hit']} "
            f"train_cache_dir={train_stats['cache_dir']} "
            f"eval_seq_len[min/avg/max]="
            f"{eval_min}/{eval_avg:.1f}/{eval_max} "
            f"eval_dropped={eval_dropped} eval_cache_hit={eval_stats['cache_hit'] if eval_stats else False} "
            f"eval_cache_dir={eval_stats['cache_dir'] if eval_stats else '<none>'}"
        )
    )
    trainer = Trainer(**trainer_kwargs)
    _log(
        (
            f"entering trainer.train() at t+{time.perf_counter() - start_time:.1f}s "
            f"(effective_train_batch_size={args.per_device_train_batch_size * args.gradient_accumulation_steps})"
        )
    )
    trainer.train(resume_from_checkpoint=args.resume_from_checkpoint or None)
    _log(f"trainer.train() completed at t+{time.perf_counter() - start_time:.1f}s; saving model")
    trainer.save_model(str(output_dir))
    _log(f"model saved to {output_dir}")


if __name__ == "__main__":
    raise SystemExit(
        "Archived Qwen3.5 trainer: execution is disabled. "
        "Build the MiniCPM5 trainer under training/adapter_pipeline instead."
    )
