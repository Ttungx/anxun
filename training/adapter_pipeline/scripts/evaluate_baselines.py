from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.evaluation import score_predictions
from training.adapter_pipeline.trainer import sha256_file


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _majority(values: Iterable[str]) -> str:
    counts = Counter(values)
    if not counts:
        raise ValueError("Baseline training rows are empty")
    return min(counts, key=lambda label: (-counts[label], label))


def _bucket(value: int | float | None, boundaries: tuple[int, ...]) -> int:
    numeric = float(value or 0)
    return sum(numeric >= boundary for boundary in boundaries)


def flow_rule_signature(row: dict[str, Any]) -> tuple[object, ...]:
    observation = row["observation"]
    header = observation["flow_header"]
    packets = observation.get("packets", [])
    first = packets[0] if packets else {}
    second = packets[1] if len(packets) > 1 else {}
    return (
        header.get("l4_protocol"),
        _bucket(header.get("packet_count"), (2, 4, 8)),
        _bucket(header.get("total_bytes"), (128, 512, 1500, 4096, 16384)),
        _bucket(header.get("duration_us"), (1, 1_000, 100_000, 1_000_000)),
        first.get("direction"),
        _bucket(first.get("transport_payload_length"), (1, 64, 512, 1200)),
        first.get("tcp_flags"),
        second.get("direction"),
        _bucket(second.get("transport_payload_length"), (1, 64, 512, 1200)),
    )


def baseline_predictions(
    train_rows: list[dict[str, Any]],
    eval_rows: list[dict[str, Any]],
) -> dict[str, list[str]]:
    global_majority = _majority(str(row["source_label"]) for row in train_rows)
    signature_labels: defaultdict[tuple[object, ...], list[str]] = defaultdict(list)
    for row in train_rows:
        signature_labels[flow_rule_signature(row)].append(str(row["source_label"]))
    rule_table = {
        signature: _majority(labels)
        for signature, labels in signature_labels.items()
    }
    return {
        "majority": [global_majority for _ in eval_rows],
        "flow_rule": [
            rule_table.get(flow_rule_signature(row), global_majority)
            for row in eval_rows
        ],
    }


def evaluate_baselines(
    *,
    train_rows: list[dict[str, Any]],
    eval_rows: list[dict[str, Any]],
    task: dict[str, Any],
) -> dict[str, Any]:
    expected = [str(row["source_label"]) for row in eval_rows]
    predictions = baseline_predictions(train_rows, eval_rows)
    reports = {
        name: score_predictions(
            expected=expected,
            predicted=inferred,
            contract_ok=[True] * len(expected),
            label_universe=task["labels"],
            benign_labels=task.get("benign_application_labels", []),
        )
        for name, inferred in predictions.items()
    }
    return {
        "schema_version": "tanwei-deterministic-baselines/v1",
        "task_id": task["task_id"],
        "train_rows": len(train_rows),
        "eval_rows": len(eval_rows),
        "baselines": reports,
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
        "predictions": [
            {
                "sample_id": row["sample_id"],
                "gold": row["source_label"],
                **{name: values[index] for name, values in predictions.items()},
            }
            for index, row in enumerate(eval_rows)
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate deterministic majority and flow-rule baselines.")
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--eval-split", choices=("validation", "test"), default="validation")
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    prepared_dir = Path(args.prepared_dir).resolve()
    task_path = Path(args.task_config).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    manifest = json.loads((prepared_dir / "manifest.json").read_text(encoding="utf-8"))
    report = evaluate_baselines(
        train_rows=_read_jsonl(prepared_dir / "train.jsonl"),
        eval_rows=_read_jsonl(prepared_dir / f"{args.eval_split}.jsonl"),
        task=task,
    )
    report.update(
        {
            "eval_split": args.eval_split,
            "dataset_manifest_sha256": sha256_file(prepared_dir / "manifest.json"),
            "task_config_sha256": sha256_file(task_path),
            "dataset_evidence_scope": manifest.get("evidence_scope"),
            "dataset_dropped_reasons": manifest.get("dropped_reasons", {}),
        }
    )
    report_path = Path(args.report_file).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "predictions"},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
