from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import time

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.evaluation import score_predictions, select_stratified_rows
from training.adapter_pipeline.task_contract import parse_task_prediction
from training.adapter_pipeline.trainer import sha256_file, validate_package_versions


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate MiniCPM5 base or LoRA with original no-think template.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--eval-file", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--adapter-path")
    parser.add_argument("--max-rows", type=int, default=-1)
    parser.add_argument("--max-new-tokens", type=int, default=96)
    parser.add_argument("--task-config", required=True)
    args = parser.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("Transformers evaluation requires CUDA.")
    validate_package_versions()
    model_path = Path(args.model_path).resolve()
    task_config_path = Path(args.task_config).resolve()
    task_config = json.loads(task_config_path.read_text(encoding="utf-8"))
    task_id = str(task_config["task_id"])
    label_order = [str(label) for label in task_config["labels"]]
    allowed_labels = frozenset(label_order)
    rows = [
        json.loads(line)
        for line in Path(args.eval_file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.max_rows >= 0:
        rows = select_stratified_rows(rows, max_rows=args.max_rows, label_order=label_order)
    if not rows:
        raise ValueError("Evaluation dataset is empty.")

    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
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

    expected: list[str] = []
    predicted: list[str] = []
    contract_ok: list[bool] = []
    parse_statuses: Counter[str] = Counter()
    abstain_count = 0
    predictions: list[dict[str, object]] = []
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    for index, row in enumerate(rows):
        encoding = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
            return_tensors="pt",
            return_dict=True,
        )
        input_ids = encoding["input_ids"].cuda()
        attention_mask = encoding["attention_mask"].cuda()
        item_started = time.perf_counter()
        with torch.inference_mode():
            generated = model.generate(
                input_ids=input_ids,
                attention_mask=attention_mask,
                do_sample=False,
                max_new_tokens=args.max_new_tokens,
                eos_token_id=[1, 130073],
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
            )
        content = tokenizer.decode(generated[0, input_ids.shape[1] :], skip_special_tokens=True).strip()
        try:
            parsed = parse_task_prediction(content, task_id=task_id, allowed_labels=allowed_labels)
            parse_status = "ok"
        except ValueError:
            parsed = {"task_id": task_id, "raw_label": "__invalid__", "abstain": True}
            parse_status = "invalid"
        gold = str(row["target"]["raw_label"])
        expected.append(gold)
        predicted.append(str(parsed["raw_label"]))
        contract_ok.append(parse_status == "ok")
        parse_statuses[parse_status] += 1
        abstain_count += int(bool(parsed["abstain"]))
        predictions.append(
            {
                "index": index,
                "sample_id": row.get("sample_id"),
                "gold": gold,
                "predicted": parsed["raw_label"],
                "abstain": parsed["abstain"],
                "parse_status": parse_status,
                "latency_seconds": round(time.perf_counter() - item_started, 3),
                "response": content[:500],
            }
        )

    report = score_predictions(
        expected=expected,
        predicted=predicted,
        contract_ok=contract_ok,
        abstained=[bool(item["abstain"]) for item in predictions],
        label_universe=allowed_labels,
        benign_labels=task_config.get("benign_application_labels", []),
    )
    report.update(
        {
            "schema_version": "tanwei-task-transformers-evaluation/v2",
            "task_id": task_id,
            "task_config_sha256": sha256_file(task_config_path),
            "model_config_sha256": sha256_file(model_path / "config.json"),
            "adapter_config_sha256": (
                sha256_file(adapter_path / "adapter_config.json") if adapter_path else None
            ),
            "gpu": torch.cuda.get_device_name(0),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "peak_vram_bytes": torch.cuda.max_memory_allocated(),
            "parse_status_counts": dict(parse_statuses),
            "abstain_count": abstain_count,
            "abstain_rate": abstain_count / len(rows),
            "max_new_tokens": args.max_new_tokens,
            "selection_strategy": "deterministic_label_round_robin",
            "evaluated_label_support": dict(Counter(expected)),
            "predictions": predictions,
            "evidence_support": {
                "capture_isolated": {
                    "status": "unsupported",
                    "reason": "USTC source rows omit capture identity; split evidence is proxy-group-isolated only.",
                },
                "unseen_family_or_source": {
                    "status": "unsupported",
                    "reason": "Current frozen evaluator contains one USTC source and no pre-registered unseen-family slice.",
                },
            },
        }
    )
    report_path = Path(args.report_file)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "predictions"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
