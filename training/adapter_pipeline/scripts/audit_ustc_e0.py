from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterator

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tanwei_traffic.validation import assert_no_forbidden_rendered_content
from training.adapter_pipeline.serializer import TRAIN_CHAT_TEMPLATE
from training.adapter_pipeline.task_contract import build_task_messages, validate_task_target


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run USTC E1 token and E3 leakage audit.")
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--max-rows-per-label", type=int, default=100)
    parser.add_argument("--token-p95-limit", type=int, default=1536)
    parser.add_argument("--report-file", required=True)
    return parser.parse_args()


def _iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _percentile(values: list[int], percentile: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * percentile)))
    return ordered[index]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    args = parse_args()
    from transformers import AutoTokenizer

    prepared_dir = Path(args.prepared_dir).resolve()
    task_path = Path(args.task_config).resolve()
    model_path = Path(args.model_path).resolve()
    report_path = Path(args.report_file).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    allowed_labels = frozenset(str(label) for label in task["labels"])
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True, local_files_only=True)
    tokenizer.chat_template = TRAIN_CHAT_TEMPLATE

    selected: list[dict[str, Any]] = []
    label_counts: Counter[str] = Counter()
    for row in _iter_jsonl(prepared_dir / "train.jsonl"):
        label = str(row["source_label"])
        if label_counts[label] >= args.max_rows_per_label:
            continue
        label_counts[label] += 1
        selected.append(row)

    token_lengths: list[int] = []
    for row in selected:
        assert_no_forbidden_rendered_content(str(row["llm_view"]))
        validate_task_target(row["target"], task_id=str(task["task_id"]), allowed_labels=allowed_labels)
        serialized_observation = json.dumps(row["observation"], ensure_ascii=False, sort_keys=True)
        for forbidden in ("raw_data", "raw_bytes", "payload_hex", "frame.time", "ip.src", "ip.dst"):
            if forbidden in serialized_observation.lower():
                raise ValueError(f"Forbidden field leaked into canonical observation: {forbidden}")
        messages = build_task_messages(row)
        if row.get("messages") != messages:
            raise ValueError("Stored task messages do not match deterministic task serialization")
        encoded = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=False,
            return_dict=True,
        )
        token_lengths.append(len(encoded["input_ids"]))

    report = {
        "schema_version": "tanwei-ustc-e1-e3-audit/v1",
        "model_path": str(model_path),
        "tokenizer_class": type(tokenizer).__name__,
        "task_id": task["task_id"],
        "sampled_rows": len(selected),
        "sampled_labels": dict(sorted(label_counts.items())),
        "token_length": {
            "min": min(token_lengths) if token_lengths else 0,
            "max": max(token_lengths) if token_lengths else 0,
            "p50": _percentile(token_lengths, 0.50),
            "p95": _percentile(token_lengths, 0.95),
        },
        "token_p95_limit": args.token_p95_limit,
        "forbidden_field_audit": "passed",
        "task_message_parity": "passed",
        "prepared_manifest_sha256": _sha256_file(prepared_dir / "manifest.json"),
        "task_config_sha256": _sha256_file(task_path),
    }
    if report["token_length"]["min"] < 32:
        raise RuntimeError(
            f"Token audit is invalid: minimum sequence length {report['token_length']['min']} is implausibly short"
        )
    if report["token_length"]["p95"] > args.token_p95_limit:
        raise RuntimeError(
            f"Token p95 {report['token_length']['p95']} exceeds limit {args.token_p95_limit}"
        )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
