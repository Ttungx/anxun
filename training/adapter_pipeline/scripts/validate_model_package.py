#!/usr/bin/env python3
"""Validate local RTX 4060 readiness, bounded soak, and adapter rollback."""

from __future__ import annotations

import argparse
import gc
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from artifact_manifest import verify_manifest  # noqa: E402
from training.adapter_pipeline.discriminative_adapter import (  # noqa: E402
    configure_classification_head,
    validate_saved_classification_adapter,
)
from training.adapter_pipeline.trainer import (  # noqa: E402
    EXPECTED_BASE_CONFIG_SHA256,
    sha256_file,
)


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-dir", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--soak-seconds", type=int, default=90)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding

    if not torch.cuda.is_available() or "4060" not in torch.cuda.get_device_name(0):
        raise RuntimeError("MS-01 local package validation requires the RTX 4060")
    package = Path(args.package_dir).resolve()
    model_path = Path(args.model_path).resolve()
    prepared = Path(args.prepared_dir).resolve()
    manifest = verify_manifest(package)
    capability = json.loads((package / "capability.json").read_text(encoding="utf-8"))
    if capability["promotion"]["default_enabled"] is not False:
        raise RuntimeError("ModelPackage must be default-disabled")
    if capability["runtime"]["current_model_service_compatible"] is not False:
        raise RuntimeError("SEQ_CLS package must not claim current generative runtime compatibility")
    if sha256_file(model_path / "config.json") != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("Pinned base config mismatch")

    adapter = package / "adapter"
    validate_saved_classification_adapter(adapter)
    metadata = json.loads((adapter / "classification_adapter.json").read_text(encoding="utf-8"))
    task = json.loads((package / "contracts/task.json").read_text(encoding="utf-8"))
    if metadata["labels"] != task["labels"] or metadata["task_id"] != task["task_id"]:
        raise RuntimeError("Task ontology mismatch")

    rows = [
        json.loads(line)
        for line in (prepared / "test.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ][: args.batch_size]
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    collator = DataCollatorWithPadding(tokenizer=tokenizer, padding=True)
    encoded = []
    for row in rows:
        prompt = tokenizer.apply_chat_template(
            row["messages"][:-1], tokenize=True, add_generation_prompt=True,
            enable_thinking=False, return_dict=True,
        )
        encoded.append({"input_ids": prompt["input_ids"], "attention_mask": [1] * len(prompt["input_ids"])})
    batch = {key: value.cuda() for key, value in collator(encoded).items()}

    labels = task["labels"]
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    base = AutoModelForSequenceClassification.from_pretrained(
        model_path, trust_remote_code=False, dtype=torch.bfloat16,
        attn_implementation="sdpa", num_labels=len(labels),
        id2label={i: label for i, label in enumerate(labels)},
        label2id={label: i for i, label in enumerate(labels)},
    )
    configure_classification_head(base, num_labels=len(labels), bias=True)
    model = PeftModel.from_pretrained(base, adapter, is_trainable=False).cuda().eval()
    load_seconds = time.perf_counter() - started

    latencies: list[float] = []
    iterations = 0
    deadline = time.perf_counter() + args.soak_seconds
    while time.perf_counter() < deadline or iterations < 3:
        tick = time.perf_counter()
        with torch.inference_mode():
            logits = model(**batch, use_cache=False).logits
        torch.cuda.synchronize()
        if not torch.isfinite(logits).all():
            raise RuntimeError("Non-finite adapter logits during soak")
        latencies.append((time.perf_counter() - tick) * 1000)
        iterations += 1

    with model.disable_adapter(), torch.inference_mode():
        rollback_logits = model(**batch, use_cache=False).logits
    rollback_ok = bool(torch.isfinite(rollback_logits).all())
    if not rollback_ok:
        raise RuntimeError("Base-only adapter-disabled forward is non-finite")

    report = {
        "schema_version": "tanwei-model-package-local-acceptance/v1",
        "decision": "passed",
        "package_id": capability["package_id"],
        "manifest_sha256": manifest.manifest_sha256,
        "gpu": torch.cuda.get_device_name(0),
        "dtype": "bfloat16",
        "batch_size": args.batch_size,
        "load_seconds": round(load_seconds, 3),
        "soak": {
            "requested_seconds": args.soak_seconds,
            "iterations": iterations,
            "elapsed_seconds": round(sum(latencies) / 1000, 3),
            "latency_ms_mean": round(statistics.mean(latencies), 3),
            "latency_ms_p50": round(_percentile(latencies, 0.50), 3),
            "latency_ms_p95": round(_percentile(latencies, 0.95), 3),
            "flows_per_second": round(iterations * args.batch_size / (sum(latencies) / 1000), 3),
        },
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "adapter_disabled_forward_finite": rollback_ok,
        "default_enabled": False,
        "current_model_service_compatible": False,
        "runtime_integration_handoff": "MS-02",
    }
    output = Path(args.report_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    del model, base, batch
    gc.collect()
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
