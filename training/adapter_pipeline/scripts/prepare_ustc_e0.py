from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.ustc_flow import (
    aggregate_ustc_flows,
    build_e0_rows,
    count_labels,
    iter_ustc_packets,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a bounded USTC canonical-flow E0 snapshot.")
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--train-source", required=True)
    parser.add_argument("--test-source", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser.parse_args()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def main() -> None:
    args = parse_args()
    task_path = Path(args.task_config).resolve()
    profile_path = Path(args.profile).resolve()
    source_paths = [Path(args.train_source).resolve(), Path(args.test_source).resolve()]
    output_dir = Path(args.output_dir).resolve()
    for path in (task_path, profile_path, *source_paths):
        if not path.is_file():
            raise FileNotFoundError(path)

    task = json.loads(task_path.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    allowed_labels = frozenset(str(label) for label in task["labels"])
    source_audit: dict[str, int] = {}
    observations, aggregation_stats = aggregate_ustc_flows(
        iter_ustc_packets(
            source_paths,
            allowed_labels=allowed_labels,
            label_aliases={
                str(source): str(target)
                for source, target in task.get("label_aliases", {}).items()
            },
            max_source_rows=int(profile.get("max_source_rows", -1)),
            audit_stats=source_audit,
        ),
        task_id=str(task["task_id"]),
        source_dataset=str(task["source_dataset"]),
        label_provenance=str(task["label_provenance"]),
        max_packets_per_flow=int(profile["max_packets_per_flow"]),
    )
    split_ratios = profile["split_ratios"]
    rows = build_e0_rows(
        observations,
        allowed_labels=tuple(str(label) for label in task["labels"]),
        seed=int(profile["seed"]),
        train_ratio=float(split_ratios["train"]),
        validation_ratio=float(split_ratios["validation"]),
        max_flows_per_label_per_split=int(profile["max_flows_per_label_per_split"]),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {split: output_dir / f"{split}.jsonl" for split in rows}
    for split, path in paths.items():
        _write_jsonl(path, rows[split])

    groups = {split: {str(row["group_id"]) for row in split_rows} for split, split_rows in rows.items()}
    overlap = {
        "train_validation": len(groups["train"] & groups["validation"]),
        "train_test": len(groups["train"] & groups["test"]),
        "validation_test": len(groups["validation"] & groups["test"]),
    }
    if any(overlap.values()):
        raise RuntimeError(f"Group overlap detected after deterministic split: {overlap}")
    manifest = {
        "schema_version": "tanwei-training-dataset/v3-e0",
        "evidence_scope": "proxy-group-isolated",
        "profile": profile["profile"],
        "task_id": task["task_id"],
        "observation_schema": "tanwei.flow-observation/v2",
        "llm_view": "tanwei.llm-render/v1",
        "identity_method": "dataset+hour_bucket+transport_stream+unordered_endpoints+protocol",
        "identity_limitations": [
            "source JSONL omits capture id",
            "transport stream ids are only unique inside unknown source captures",
            "originator means first observed packet after proxy grouping",
            "snapshot must not be described as capture-isolated",
        ],
        "seed": profile["seed"],
        "split_ratios": split_ratios,
        "aggregation": aggregation_stats,
        "dropped_reasons": {
            "unparseable_packet_rows": source_audit.get("unparseable_packet_rows", 0),
            "conflicting_proxy_groups": aggregation_stats["conflicting_groups"],
            "flow_cap_excluded": aggregation_stats["materialized_flows"]
            - sum(len(split_rows) for split_rows in rows.values()),
        },
        "source_rows_scanned": source_audit.get("source_rows_scanned", 0),
        "parsed_packet_rows": source_audit.get("parsed_packet_rows", 0),
        "counts": {split: len(split_rows) for split, split_rows in rows.items()},
        "labels": {split: count_labels(split_rows) for split, split_rows in rows.items()},
        "group_counts": {split: len(group_ids) for split, group_ids in groups.items()},
        "group_overlap": overlap,
        "task_config_sha256": _sha256_file(task_path),
        "profile_sha256": _sha256_file(profile_path),
        "source_sha256": {path.name: _sha256_file(path) for path in source_paths},
        "output_sha256": {split: _sha256_file(path) for split, path in paths.items()},
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
