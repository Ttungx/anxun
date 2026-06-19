from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from training.train.edge_trafficllm_vllm.dataset_utils import (
    build_training_record,
    load_plan,
    load_records,
    map_label,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare contract-aligned train/eval JSONL files.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser.parse_args()


def _slice(rows: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    if limit < 0:
        return list(rows)
    return rows[:limit]


def _resolve_dataset_source_path(plan_path: Path, dataset_path: str) -> Path:
    source_path = (plan_path.parent / dataset_path).resolve()
    if source_path.exists():
        return source_path

    worktree_marker = ".worktrees"
    if worktree_marker not in plan_path.parts:
        return source_path

    marker_index = plan_path.parts.index(worktree_marker)
    if marker_index + 1 >= len(plan_path.parts):
        return source_path

    repo_root = Path(*plan_path.parts[:marker_index])
    worktree_root = repo_root / worktree_marker / plan_path.parts[marker_index + 1]
    fallback_base = repo_root / plan_path.parent.relative_to(worktree_root)
    return (fallback_base / dataset_path).resolve()


def _append_rows(
    grouped: defaultdict[str, list[dict[str, str]]],
    dataset_name: str,
    source_path: Path,
    plan: dict[str, object],
) -> None:
    if not source_path.exists():
        raise FileNotFoundError(f"Missing dataset source file: {source_path}")
    records = load_records(source_path)
    if not records:
        raise ValueError(f"Empty dataset source file: {source_path}")
    for raw in records:
        label = map_label(dataset_name, str(raw["output"]), plan)
        grouped[label].append(build_training_record(dataset_name, raw, label))


def main() -> None:
    args = parse_args()
    plan_path = Path(args.plan).resolve()
    plan = load_plan(plan_path)
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    train_grouped: defaultdict[str, list[dict[str, str]]] = defaultdict(list)
    eval_grouped: defaultdict[str, list[dict[str, str]]] = defaultdict(list)
    for dataset_name in profile["datasets"]:
        dataset = plan["datasets"][dataset_name]
        _append_rows(train_grouped, dataset_name, _resolve_dataset_source_path(plan_path, dataset["train_file"]), plan)
        test_file = dataset.get("test_file")
        if test_file:
            _append_rows(eval_grouped, dataset_name, _resolve_dataset_source_path(plan_path, test_file), plan)

    train_rows: list[dict[str, str]] = []
    eval_rows: list[dict[str, str]] = []
    for _, rows in sorted(train_grouped.items()):
        train_rows.extend(_slice(rows, int(profile["train_per_label"])))
    for _, rows in sorted(eval_grouped.items()):
        eval_rows.extend(_slice(rows, int(profile["eval_per_label"])))

    (output_dir / "train.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in train_rows),
        encoding="utf-8",
    )
    (output_dir / "eval.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in eval_rows),
        encoding="utf-8",
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(
            {
                "profile": profile["profile"],
                "train_count": len(train_rows),
                "eval_count": len(eval_rows),
                "train_labels": {label: len(rows) for label, rows in sorted(train_grouped.items())},
                "eval_labels": {label: len(rows) for label, rows in sorted(eval_grouped.items())},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
