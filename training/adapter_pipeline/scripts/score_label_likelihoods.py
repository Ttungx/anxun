from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.evaluation import score_predictions, select_stratified_rows
from training.adapter_pipeline.trainer import sha256_file, validate_package_versions


TARGET_PREFIX = '{"abstain":false,"raw_label":"'
TARGET_SUFFIX = '"'


def rank_scores(labels: list[str], scores: list[float]) -> tuple[str, float]:
    ranked = sorted(zip(scores, labels), reverse=True)
    margin = ranked[0][0] - ranked[1][0] if len(ranked) > 1 else 0.0
    return ranked[0][1], margin


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Diagnose class discrimination with constrained label-sequence likelihoods."
    )
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--eval-file", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--adapter-path")
    parser.add_argument("--max-rows", type=int, default=20)
    parser.add_argument("--candidate-batch-size", type=int, default=2)
    args = parser.parse_args()
    if args.candidate_batch_size < 1 or args.candidate_batch_size > 4:
        raise ValueError("candidate-batch-size must be between 1 and 4 for local diagnostics")

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("Label likelihood scoring requires CUDA.")
    validate_package_versions()
    model_path = Path(args.model_path).resolve()
    task_path = Path(args.task_config).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    labels = [str(label) for label in task["labels"]]
    rows = [
        json.loads(line)
        for line in Path(args.eval_file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows = select_stratified_rows(rows, max_rows=args.max_rows, label_order=labels)
    if not rows:
        raise ValueError("Evaluation dataset is empty.")

    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
    )
    adapter_path = Path(args.adapter_path).resolve() if args.adapter_path else None
    if adapter_path:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter_path, is_trainable=False)
    model = model.cuda().eval()

    sum_predictions: list[str] = []
    mean_predictions: list[str] = []
    expected: list[str] = []
    predictions: list[dict[str, Any]] = []
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    prefix_ids = tokenizer(TARGET_PREFIX, add_special_tokens=False).input_ids

    for row in rows:
        prompt_encoding = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
            return_dict=True,
        )
        prompt_ids = prompt_encoding["input_ids"]
        base_ids = list(prompt_ids) + list(prefix_ids)
        candidate_ids = [
            tokenizer(label + TARGET_SUFFIX, add_special_tokens=False).input_ids
            for label in labels
        ]
        sum_scores: list[float] = []
        mean_scores: list[float] = []
        start = len(base_ids)
        for chunk_start in range(0, len(candidate_ids), args.candidate_batch_size):
            chunk_ids = candidate_ids[chunk_start : chunk_start + args.candidate_batch_size]
            sequences = [base_ids + ids for ids in chunk_ids]
            width = max(len(sequence) for sequence in sequences)
            input_ids = torch.full(
                (len(sequences), width),
                int(tokenizer.pad_token_id),
                dtype=torch.long,
                device="cuda",
            )
            attention_mask = torch.zeros_like(input_ids)
            for index, sequence in enumerate(sequences):
                input_ids[index, : len(sequence)] = torch.tensor(sequence, device="cuda")
                attention_mask[index, : len(sequence)] = 1
            with torch.inference_mode():
                logits = model(input_ids=input_ids, attention_mask=attention_mask).logits.float()
                log_probs = torch.log_softmax(logits, dim=-1)
            for index, ids in enumerate(chunk_ids):
                token_scores = [
                    float(log_probs[index, start + offset - 1, token_id].item())
                    for offset, token_id in enumerate(ids)
                ]
                total = sum(token_scores)
                sum_scores.append(total)
                mean_scores.append(total / len(token_scores))
            del logits, log_probs, input_ids, attention_mask
        sum_label, sum_margin = rank_scores(labels, sum_scores)
        mean_label, mean_margin = rank_scores(labels, mean_scores)
        gold = str(row["target"]["raw_label"])
        expected.append(gold)
        sum_predictions.append(sum_label)
        mean_predictions.append(mean_label)
        predictions.append(
            {
                "sample_id": row.get("sample_id"),
                "gold": gold,
                "sum_prediction": sum_label,
                "sum_margin": sum_margin,
                "mean_prediction": mean_label,
                "mean_margin": mean_margin,
                "sum_scores": dict(zip(labels, sum_scores)),
                "mean_scores": dict(zip(labels, mean_scores)),
            }
        )

    report = {
        "schema_version": "tanwei-label-likelihood-diagnostic/v1",
        "task_id": task["task_id"],
        "total": len(rows),
        "selection_strategy": "deterministic_label_round_robin",
        "candidate_batch_size": args.candidate_batch_size,
        "model_config_sha256": sha256_file(model_path / "config.json"),
        "adapter_config_sha256": (
            sha256_file(adapter_path / "adapter_config.json") if adapter_path else None
        ),
        "task_config_sha256": sha256_file(task_path),
        "gpu": torch.cuda.get_device_name(0),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "sum_sequence_probability": score_predictions(
            expected=expected,
            predicted=sum_predictions,
            contract_ok=[True] * len(expected),
            label_universe=labels,
            benign_labels=task.get("benign_application_labels", []),
        ),
        "mean_token_log_probability": score_predictions(
            expected=expected,
            predicted=mean_predictions,
            contract_ok=[True] * len(expected),
            label_universe=labels,
            benign_labels=task.get("benign_application_labels", []),
        ),
        "sum_prediction_counts": dict(Counter(sum_predictions)),
        "mean_prediction_counts": dict(Counter(mean_predictions)),
        "predictions": predictions,
    }
    output = Path(args.report_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "total": report["total"],
                "gpu": report["gpu"],
                "elapsed_seconds": report["elapsed_seconds"],
                "peak_vram_bytes": report["peak_vram_bytes"],
                "sum_accuracy": report["sum_sequence_probability"]["accuracy"],
                "sum_macro_f1": report["sum_sequence_probability"]["macro_f1"],
                "sum_prediction_counts": report["sum_prediction_counts"],
                "mean_accuracy": report["mean_token_log_probability"]["accuracy"],
                "mean_macro_f1": report["mean_token_log_probability"]["macro_f1"],
                "mean_prediction_counts": report["mean_prediction_counts"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
