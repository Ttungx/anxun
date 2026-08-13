from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.dataset import (
    UnmappedLabelError,
    build_training_record,
    iter_records,
    load_plan,
    map_label,
    should_exclude_raw_label,
    training_group_fingerprint,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare bounded contract-aligned train/eval JSONL files.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser.parse_args()


def _resolve_dataset_source_path(plan_path: Path, dataset_path: str) -> Path:
    source_path = (plan_path.parent / dataset_path).resolve()
    if source_path.exists():
        return source_path
    marker = ".worktrees"
    if marker not in plan_path.parts:
        return source_path
    marker_index = plan_path.parts.index(marker)
    if marker_index + 1 >= len(plan_path.parts):
        return source_path
    repo_root = Path(*plan_path.parts[:marker_index])
    worktree_root = repo_root / marker / plan_path.parts[marker_index + 1]
    fallback_base = repo_root / plan_path.parent.relative_to(worktree_root)
    return (fallback_base / dataset_path).resolve()


def _stable_seed(seed: int, dataset_name: str, split: str) -> int:
    digest = hashlib.sha256(f"{seed}:{dataset_name}:{split}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _collect_source(
    *,
    dataset_name: str,
    split: str,
    source_path: Path,
    plan: dict[str, Any],
    limit_per_label: int,
    max_source_rows: int,
    seed: int,
    blocked_groups: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not source_path.exists():
        raise FileNotFoundError(f"Missing dataset source file: {source_path}")
    if source_path.stat().st_size == 0:
        raise ValueError(f"Empty dataset source file: {source_path}")

    rng = random.Random(_stable_seed(seed, dataset_name, split))
    buckets: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_label: Counter[str] = Counter()
    excluded = 0
    unmapped: Counter[str] = Counter()
    seen_groups: dict[str, str] = {}
    duplicate_rows = 0
    blocked_rows = 0
    scanned = 0

    for raw in iter_records(source_path):
        scanned += 1
        if max_source_rows > 0 and scanned > max_source_rows:
            scanned -= 1
            break
        raw_label = str(raw.get("output", ""))
        if should_exclude_raw_label(dataset_name, raw_label, plan):
            excluded += 1
            continue
        try:
            label = map_label(dataset_name, raw_label, plan)
        except UnmappedLabelError:
            unmapped[raw_label] += 1
            continue
        record = build_training_record(dataset_name, raw, label)
        group_id = training_group_fingerprint(dataset_name, record)
        previous_label = seen_groups.get(group_id)
        if previous_label is not None:
            if previous_label != label:
                raise ValueError(
                    f"Conflicting labels inside {dataset_name}/{split} group {group_id}: "
                    f"{previous_label} vs {label}"
                )
            duplicate_rows += 1
            continue
        blocked_label = (blocked_groups or {}).get(group_id)
        if blocked_label is not None:
            if blocked_label != label:
                raise ValueError(
                    f"Conflicting labels across split boundary for {dataset_name} group {group_id}: "
                    f"{blocked_label} vs {label}"
                )
            blocked_rows += 1
            continue
        seen_groups[group_id] = label
        seen_by_label[label] += 1
        record["group_id"] = group_id
        record["source_dataset"] = dataset_name
        record["source_split"] = split
        bucket = buckets[label]
        if limit_per_label < 0 or len(bucket) < limit_per_label:
            bucket.append(record)
        else:
            replacement = rng.randrange(seen_by_label[label])
            if replacement < limit_per_label:
                bucket[replacement] = record

    if scanned == 0:
        raise ValueError(f"Empty dataset source file: {source_path}")
    if unmapped:
        preview = dict(unmapped.most_common(5))
        raise UnmappedLabelError(
            f"Unmapped labels in {dataset_name}/{split}: {preview}; "
            "mapping must be explicit before training"
        )

    selected = [row for label in sorted(buckets) for row in buckets[label]]
    rng.shuffle(selected)
    return selected, {
        "path": str(source_path),
        "bytes": source_path.stat().st_size,
        "scanned_rows": scanned,
        "excluded_rows": excluded,
        "duplicate_rows": duplicate_rows,
        "blocked_cross_split_rows": blocked_rows,
        "observed_labels": dict(sorted(seen_by_label.items())),
        "selected_labels": {label: len(rows) for label, rows in sorted(buckets.items())},
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cap_rows_per_label(rows: list[dict[str, Any]], limit: int, seed: int) -> list[dict[str, Any]]:
    if limit < 0:
        return rows
    grouped: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[json.loads(row["output"])["label"]].append(row)
    selected: list[dict[str, Any]] = []
    for label, label_rows in sorted(grouped.items()):
        rng = random.Random(_stable_seed(seed, "global", label))
        rng.shuffle(label_rows)
        selected.extend(label_rows[:limit])
    return selected


def main() -> None:
    args = parse_args()
    plan_path = Path(args.plan).resolve()
    profile_path = Path(args.profile).resolve()
    plan = load_plan(plan_path)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    seed = int(profile.get("seed", 42))
    max_source_rows = int(profile.get("max_source_rows", -1))
    train_limit = int(profile.get("train_per_dataset_label", profile.get("train_per_label", -1)))
    eval_limit = int(profile.get("eval_per_dataset_label", profile.get("eval_per_label", -1)))
    train_rows: list[dict[str, Any]] = []
    eval_rows: list[dict[str, Any]] = []
    source_stats: dict[str, Any] = {}

    selected_groups: dict[str, dict[str, str]] = {"train": {}, "eval": {}}
    for split, key, limit, destination in (
        ("train", "train_file", train_limit, train_rows),
        ("eval", "test_file", eval_limit, eval_rows),
    ):
        for dataset_name in profile["datasets"]:
            dataset = plan["datasets"][dataset_name]
            relative_path = dataset.get(key)
            if not relative_path:
                continue
            blocked_groups = dict(selected_groups["train"])
            if split == "eval":
                blocked_groups.update(selected_groups["eval"])
            selected, stats = _collect_source(
                dataset_name=dataset_name,
                split=split,
                source_path=_resolve_dataset_source_path(plan_path, relative_path),
                plan=plan,
                limit_per_label=limit,
                max_source_rows=max_source_rows,
                seed=seed,
                blocked_groups=blocked_groups,
            )
            destination.extend(selected)
            selected_groups[split].update(
                {str(row["group_id"]): json.loads(row["output"])["label"] for row in selected}
            )
            source_stats[f"{dataset_name}:{split}"] = stats

    train_rows = _cap_rows_per_label(train_rows, int(profile.get("train_per_label_total", -1)), seed)
    eval_rows = _cap_rows_per_label(eval_rows, int(profile.get("eval_per_label_total", -1)), seed + 1)
    random.Random(seed).shuffle(train_rows)
    random.Random(seed + 1).shuffle(eval_rows)
    train_path = output_dir / "train.jsonl"
    eval_path = output_dir / "eval.jsonl"
    _write_jsonl(train_path, train_rows)
    _write_jsonl(eval_path, eval_rows)

    train_labels = Counter(json.loads(row["output"])["label"] for row in train_rows)
    eval_labels = Counter(json.loads(row["output"])["label"] for row in eval_rows)
    final_train_groups = {str(row["group_id"]) for row in train_rows}
    final_eval_groups = {str(row["group_id"]) for row in eval_rows}
    manifest = {
        "schema_version": "tanwei-training-dataset/v2",
        "profile": profile["profile"],
        "profile_path": str(profile_path),
        "source_config_sha256": _sha256_file(plan_path),
        "profile_sha256": _sha256_file(profile_path),
        "train_sha256": _sha256_file(train_path),
        "eval_sha256": _sha256_file(eval_path),
        "seed": seed,
        "train_count": len(train_rows),
        "eval_count": len(eval_rows),
        "train_labels": dict(sorted(train_labels.items())),
        "eval_labels": dict(sorted(eval_labels.items())),
        "unsupported_labels": ["Scan", "DDoS", "Suspicious"],
        "grouping_method": "dataset+hour_bucket+transport_stream+five_tuple; exact sanitized record fallback",
        "train_group_count": len(final_train_groups),
        "eval_group_count": len(final_eval_groups),
        "train_eval_group_overlap": len(final_train_groups.intersection(final_eval_groups)),
        "source_stats": source_stats,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
