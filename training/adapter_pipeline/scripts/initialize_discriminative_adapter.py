from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.discriminative_adapter import (
    ARTIFACT_METADATA,
    _artifact_metadata,
    configure_classification_head,
)
from training.adapter_pipeline.trainer import LORA_TARGET_MODULES, select_rows_per_label, sha256_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a MiniCPM5 classification adapter from frozen features")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--rows-per-label", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--head-steps", type=int, default=600)
    parser.add_argument("--head-learning-rate", type=float, default=0.01)
    parser.add_argument(
        "--class-weighting",
        choices=("none", "inverse_frequency"),
        default="none",
    )
    args = parser.parse_args()

    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required")
    model_path = Path(args.model_path).resolve()
    prepared_dir = Path(args.prepared_dir).resolve()
    task_path = Path(args.task_config).resolve()
    profile_path = Path(args.profile).resolve()
    output_dir = Path(args.output_dir).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    labels = [str(label) for label in task["labels"]]
    label_to_id = {label: index for index, label in enumerate(labels)}
    rows = [json.loads(line) for line in (prepared_dir / "train.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = select_rows_per_label(rows, args.rows_per_label)
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    started = time.perf_counter()
    causal = AutoModelForCausalLM.from_pretrained(
        model_path, trust_remote_code=False, dtype=torch.bfloat16, attn_implementation="sdpa"
    ).cuda().eval()
    backbone = causal.model
    vectors = []
    for start in range(0, len(rows), args.batch_size):
        batch_rows = rows[start : start + args.batch_size]
        token_rows = [
            tokenizer.apply_chat_template(
                row["messages"][:-1], tokenize=True, add_generation_prompt=True,
                enable_thinking=False, return_dict=True,
            )["input_ids"]
            for row in batch_rows
        ]
        width = max(map(len, token_rows))
        input_ids = torch.full((len(token_rows), width), tokenizer.pad_token_id, dtype=torch.long, device="cuda")
        attention_mask = torch.zeros_like(input_ids)
        for index, ids in enumerate(token_rows):
            input_ids[index, : len(ids)] = torch.tensor(ids, device="cuda")
            attention_mask[index, : len(ids)] = 1
        with torch.inference_mode():
            hidden = backbone(input_ids=input_ids, attention_mask=attention_mask, use_cache=False).last_hidden_state
        pooled = hidden[torch.arange(len(token_rows), device="cuda"), attention_mask.sum(dim=1) - 1]
        vectors.append(pooled.float().cpu())
    features = torch.cat(vectors)
    targets = torch.tensor([label_to_id[str(row["source_label"])] for row in rows], dtype=torch.long)
    class_counts = torch.bincount(targets, minlength=len(labels)).float()
    if bool((class_counts == 0).any()):
        raise RuntimeError("Initializer dataset does not cover every task label")
    class_weights = (
        class_counts.sum() / (len(labels) * class_counts)
        if args.class_weighting == "inverse_frequency"
        else torch.ones_like(class_counts)
    )
    mean = features.mean(dim=0, keepdim=True)
    std = features.std(dim=0, keepdim=True).clamp_min(1e-5)
    normalized = ((features - mean) / std).cuda()
    targets = targets.cuda()
    class_weights = class_weights.cuda()
    torch.manual_seed(42)
    head = torch.nn.Linear(features.shape[1], len(labels), bias=True).cuda()
    optimizer = torch.optim.AdamW(head.parameters(), lr=args.head_learning_rate, weight_decay=0.001)
    for _ in range(args.head_steps):
        optimizer.zero_grad(set_to_none=True)
        loss = torch.nn.functional.cross_entropy(
            head(normalized), targets, weight=class_weights
        )
        loss.backward()
        optimizer.step()
    with torch.inference_mode():
        train_accuracy = float((head(normalized).argmax(dim=-1) == targets).float().mean())
        normalized_weight = head.weight.detach().cpu()
        raw_weight = normalized_weight / std
        raw_bias = head.bias.detach().cpu() - (normalized_weight * mean / std).sum(dim=1)
    final_loss = float(loss.detach().cpu())
    del head, optimizer, normalized, targets, causal, backbone
    torch.cuda.empty_cache()

    base = AutoModelForSequenceClassification.from_pretrained(
        model_path, trust_remote_code=False, dtype=torch.bfloat16,
        attn_implementation="sdpa", num_labels=len(labels),
        id2label={index: label for index, label in enumerate(labels)}, label2id=label_to_id,
    )
    configure_classification_head(base, num_labels=len(labels), bias=True)
    model = get_peft_model(
        base,
        LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
                   task_type=TaskType.SEQ_CLS, target_modules=LORA_TARGET_MODULES),
    )
    saved_head = model.base_model.model.score.modules_to_save["default"]
    saved_head.weight.data.copy_(raw_weight.to(saved_head.weight.dtype))
    saved_head.bias.data.copy_(raw_bias.to(saved_head.bias.dtype))
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(output_dir, safe_serialization=True)
    metadata = _artifact_metadata(
        profile_path=profile_path, task_path=task_path,
        manifest_path=prepared_dir / "manifest.json", model_path=model_path,
        labels=labels, task_id=task["task_id"], head_bias=True,
    )
    metadata["initializer"] = {
        "kind": "frozen-standardized-linear-head/v1",
        "rows": len(rows), "head_steps": args.head_steps,
        "head_learning_rate": args.head_learning_rate,
        "class_weighting": args.class_weighting,
        "class_counts": {
            label: int(class_counts[index].item())
            for index, label in enumerate(labels)
        },
        "train_accuracy": train_accuracy, "final_loss": final_loss,
    }
    (output_dir / ARTIFACT_METADATA).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report = {
        "rows": len(rows), "train_accuracy": train_accuracy, "final_loss": final_loss,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "adapter_weights_sha256": sha256_file(output_dir / "adapter_model.safetensors"),
    }
    (output_dir / "initializer_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
