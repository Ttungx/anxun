from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.discriminative_adapter import (
    ARTIFACT_METADATA,
    POOLING_CONTRACT,
    configure_classification_head,
    validate_saved_classification_adapter,
)
from training.adapter_pipeline.evaluation import score_predictions
from training.adapter_pipeline.trainer import select_rows_per_label, sha256_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a MiniCPM5 discriminative LoRA adapter")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--adapter-path", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--split", choices=("validation", "test"), default="validation")
    parser.add_argument("--rows-per-label", type=int, default=-1)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding

    if not torch.cuda.is_available():
        raise RuntimeError("Discriminative adapter evaluation requires CUDA")
    if not 1 <= args.batch_size <= 32:
        raise ValueError("batch-size must be between 1 and 32")
    model_path = Path(args.model_path).resolve()
    adapter_path = Path(args.adapter_path).resolve()
    prepared_dir = Path(args.prepared_dir).resolve()
    task_path = Path(args.task_config).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    labels = [str(label) for label in task["labels"]]
    label_to_id = {label: index for index, label in enumerate(labels)}
    benign_labels = [str(label) for label in task["benign_application_labels"]]
    metadata = json.loads((adapter_path / ARTIFACT_METADATA).read_text(encoding="utf-8"))
    if metadata["task_id"] != task["task_id"]:
        raise RuntimeError("Adapter task_id does not match task config")
    if metadata["labels"] != labels:
        raise RuntimeError("Adapter label ontology/order does not match task config")
    if metadata["pooling_contract"] != POOLING_CONTRACT:
        raise RuntimeError("Adapter pooling contract mismatch")
    if metadata["task_config_sha256"] != sha256_file(task_path):
        raise RuntimeError("Adapter task config identity mismatch")
    validate_saved_classification_adapter(adapter_path)

    rows = [
        json.loads(line)
        for line in (prepared_dir / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.rows_per_label > 0:
        rows = select_rows_per_label(rows, args.rows_per_label)
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    collator = DataCollatorWithPadding(tokenizer=tokenizer, padding=True)

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    base = AutoModelForSequenceClassification.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        num_labels=len(labels),
        id2label={index: label for index, label in enumerate(labels)},
        label2id=label_to_id,
    )
    configure_classification_head(
        base,
        num_labels=len(labels),
        bias=bool(metadata.get("head", {}).get("bias", False)),
    )
    model = PeftModel.from_pretrained(base, adapter_path, is_trainable=False).cuda().eval()
    expected: list[str] = []
    predicted: list[str] = []
    confidences: list[float] = []
    for start in range(0, len(rows), args.batch_size):
        batch_rows = rows[start : start + args.batch_size]
        encoded = []
        for row in batch_rows:
            prompt = tokenizer.apply_chat_template(
                row["messages"][:-1],
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
                return_dict=True,
            )
            encoded.append(
                {"input_ids": prompt["input_ids"], "attention_mask": [1] * len(prompt["input_ids"])}
            )
        batch = {key: value.cuda() for key, value in collator(encoded).items()}
        with torch.inference_mode():
            probabilities = model(**batch, use_cache=False).logits.float().softmax(dim=-1)
        prediction_ids = probabilities.argmax(dim=-1).cpu().tolist()
        expected.extend(str(row["source_label"]) for row in batch_rows)
        predicted.extend(labels[index] for index in prediction_ids)
        confidences.extend(probabilities.max(dim=-1).values.cpu().tolist())

    metrics = score_predictions(
        expected=expected,
        predicted=predicted,
        contract_ok=[True] * len(expected),
        label_universe=labels,
        benign_labels=benign_labels,
    )
    metrics["prediction_counts"] = dict(sorted(Counter(predicted).items()))
    report = {
        "schema_version": "tanwei-discriminative-adapter-evaluation/v1",
        "task_id": task["task_id"],
        "split": args.split,
        "rows": len(rows),
        "rows_per_label": args.rows_per_label,
        "batch_size": args.batch_size,
        "gpu": torch.cuda.get_device_name(0),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "adapter_config_sha256": sha256_file(adapter_path / "adapter_config.json"),
        "adapter_weights_sha256": sha256_file(adapter_path / "adapter_model.safetensors"),
        "artifact_metadata_sha256": sha256_file(adapter_path / ARTIFACT_METADATA),
        "dataset_manifest_sha256": sha256_file(prepared_dir / "manifest.json"),
        "task_config_sha256": sha256_file(task_path),
        "pooling_contract": POOLING_CONTRACT,
        "confidence_mean": sum(confidences) / len(confidences),
        "metrics": metrics,
        "evidence_limit": "Same-source proxy-group-isolated diagnostic only; no capture-isolated or production claim.",
    }
    output = Path(args.report_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "rows": report["rows"],
                "elapsed_seconds": report["elapsed_seconds"],
                "peak_vram_bytes": report["peak_vram_bytes"],
                "accuracy": metrics["accuracy"],
                "macro_f1": metrics["macro_f1"],
                "benign_false_positive_rate": metrics["benign_false_positive_rate"],
                "prediction_counts": metrics["prediction_counts"],
                "confidence_mean": report["confidence_mean"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
