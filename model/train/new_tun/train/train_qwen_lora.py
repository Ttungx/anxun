from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path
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


def build_dataset(path: Path, tokenizer: Any, max_length: int, system_prompt: str) -> Any:
    from datasets import Dataset

    tokenized_rows: list[dict[str, Any]] = []
    for raw_record in load_records(path):
        normalized = normalize_record(raw_record, system_prompt)
        row = tokenize_messages(normalized["messages"], tokenizer, max_length)
        if row is not None:
            tokenized_rows.append(row)
    return Dataset.from_list(tokenized_rows)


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

    try:
        model = AutoModelForImageTextToText.from_pretrained(**common_kwargs)
    except Exception:
        model = AutoModelForCausalLM.from_pretrained(**common_kwargs)

    return tokenizer, model, bf16, fp16


def build_peft_model(args: argparse.Namespace, model: Any) -> Any:
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model

    if args.adapter_path:
        return PeftModel.from_pretrained(model, args.adapter_path, is_trainable=True)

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
    return get_peft_model(model, lora_config)


def main() -> None:
    from transformers import Trainer, TrainingArguments, set_seed

    args = parse_args()
    set_seed(args.seed)

    tokenizer, model, bf16, fp16 = load_tokenizer_and_model(args)
    model = build_peft_model(args, model)

    if args.gradient_checkpointing and hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()

    train_dataset = build_dataset(
        Path(args.train_file),
        tokenizer,
        args.max_length,
        args.system_prompt,
    )
    eval_dataset = None
    if args.validation_file:
        eval_dataset = build_dataset(
            Path(args.validation_file),
            tokenizer,
            args.max_length,
            args.system_prompt,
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
    training_args = TrainingArguments(**training_args_kwargs)
    trainer_kwargs = build_trainer_init_kwargs(
        base_kwargs={
            "model": model,
            "args": training_args,
            "train_dataset": train_dataset,
            "eval_dataset": eval_dataset,
        },
        tokenizer=tokenizer,
        accepted_params=set(inspect.signature(Trainer.__init__).parameters),
    )
    trainer = Trainer(**trainer_kwargs)
    trainer.train(resume_from_checkpoint=args.resume_from_checkpoint or None)
    trainer.save_model(str(output_dir))


if __name__ == "__main__":
    main()
