from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = PROJECT_ROOT / "new_tun"


def write_manifest(path: Path, payload: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def rewrite_task_paths(tasks_payload: dict[str, object], dataset_prefix: str) -> dict[str, object]:
    rewritten = json.loads(json.dumps(tasks_payload, ensure_ascii=False))
    tasks = rewritten.get("tasks", {})
    for task_config in tasks.values():
        for key in ("train_file", "label_file"):
            value = task_config.get(key, "")
            if value:
                task_config[key] = f"{dataset_prefix.rstrip('/')}/{value}"
    return rewritten


def resolve_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (PROJECT_ROOT / path).resolve()
    return path


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def dataset_bundle_path(path: Path) -> Path:
    try:
        relative = path.relative_to(PROJECT_ROOT)
        return Path("datasets") / relative
    except ValueError:
        return Path("datasets") / path.name


def collect_dataset_sources(
    *,
    args: argparse.Namespace,
    tasks_payload: dict[str, object],
) -> set[Path]:
    dataset_paths: set[Path] = set()

    if args.instruction_file:
        dataset_paths.add(resolve_path(args.instruction_file))
    if args.traffic_file:
        dataset_paths.add(resolve_path(args.traffic_file))

    tasks = tasks_payload.get("tasks", {})
    if not isinstance(tasks, dict):
        return dataset_paths

    if args.mode == "stage2-all":
        for task_config in tasks.values():
            if not isinstance(task_config, dict):
                continue
            for key in ("train_file", "label_file"):
                value = str(task_config.get(key, "")).strip()
                if value:
                    dataset_paths.add(resolve_path(value))

    if args.mode == "stage2-task" and args.task_code:
        task_config = tasks.get(args.task_code.upper(), {})
        if isinstance(task_config, dict):
            for key in ("train_file", "label_file"):
                value = str(task_config.get(key, "")).strip()
                if value:
                    dataset_paths.add(resolve_path(value))

    return dataset_paths


def default_instruction_bundle_path(tasks_payload: dict[str, object]) -> str:
    tasks = tasks_payload.get("tasks", {})
    if not isinstance(tasks, dict):
        return ""
    task_config = tasks.get("NLP", {})
    if not isinstance(task_config, dict):
        return ""
    train_file = str(task_config.get("train_file", "")).strip()
    if not train_file:
        return ""
    return dataset_bundle_path(resolve_path(train_file)).as_posix()


def zip_bundle(bundle_dir: Path) -> Path:
    zip_path = bundle_dir.with_suffix(".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for file_path in bundle_dir.rglob("*"):
            if file_path.is_file():
                handle.write(file_path, file_path.relative_to(bundle_dir))
    return zip_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a Colab upload bundle for new_tun.")
    parser.add_argument("--bundle-root", default=str(PROJECT_ROOT / "colab_bundle"))
    parser.add_argument("--bundle-name", default="new_tun_bundle")
    parser.add_argument("--mode", choices=["stage1", "stage2-task", "stage2-all"], required=True)
    parser.add_argument("--task-code", default="")
    parser.add_argument("--instruction-file", default="")
    parser.add_argument("--traffic-file", default="")
    parser.add_argument("--zip", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    bundle_root = resolve_path(args.bundle_root)
    bundle_dir = bundle_root / args.bundle_name
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    shutil.copytree(PACKAGE_ROOT, bundle_dir / "new_tun", dirs_exist_ok=True)

    tasks_config_path = PACKAGE_ROOT / "config" / "tasks.json"
    tasks_payload = json.loads(tasks_config_path.read_text(encoding="utf-8"))

    for dataset_path in sorted(collect_dataset_sources(args=args, tasks_payload=tasks_payload)):
        copy_file(dataset_path, bundle_dir / dataset_bundle_path(dataset_path))

    instruction_dst = ""
    if args.instruction_file:
        instruction_dst = dataset_bundle_path(resolve_path(args.instruction_file)).as_posix()
    elif args.mode == "stage2-all":
        instruction_dst = default_instruction_bundle_path(tasks_payload)

    traffic_dst = ""
    if args.traffic_file:
        traffic_dst = dataset_bundle_path(resolve_path(args.traffic_file)).as_posix()

    write_manifest(
        bundle_dir / "manifest.json",
        {
            "mode": args.mode,
            "task_code": args.task_code,
            "instruction_file": instruction_dst,
            "traffic_file": traffic_dst,
            "tasks_config": "new_tun/config/tasks.bundle.json",
        },
    )

    bundle_tasks_config_path = bundle_dir / "new_tun" / "config" / "tasks.bundle.json"
    rewritten_tasks = rewrite_task_paths(
        tasks_payload,
        "datasets",
    )
    bundle_tasks_config_path.write_text(
        json.dumps(rewritten_tasks, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if args.zip:
        zip_path = zip_bundle(bundle_dir)
        print(f"Created zip bundle: {zip_path}")
    else:
        print(f"Created bundle directory: {bundle_dir}")


if __name__ == "__main__":
    main()
