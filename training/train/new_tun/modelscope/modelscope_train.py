from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from new_tun.colab.colab_train import build_command


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ModelScope launcher for new_tun.")
    parser.add_argument("--mode", choices=["stage1", "stage2-task", "stage2-all"], required=True)

    model_group = parser.add_mutually_exclusive_group(required=True)
    model_group.add_argument("--model-path", default="")
    model_group.add_argument("--model-id", default="")

    parser.add_argument("--model-revision", default="")
    parser.add_argument("--model-cache-dir", default="")
    parser.add_argument("--instruction-file", default="")
    parser.add_argument("--traffic-file", default="")
    parser.add_argument("--tasks-config", default="new_tun/config/tasks.json")
    parser.add_argument("--stage1-output", default="outputs/qwen3.5-traffic-instruction")
    parser.add_argument("--outputs-root", default="outputs")
    parser.add_argument("--task-code", default="")
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--num-train-epochs", type=float, default=1.0)
    return parser.parse_args()


def resolve_model_path(args: argparse.Namespace) -> str:
    if args.model_path:
        return args.model_path

    try:
        from modelscope import snapshot_download
    except ImportError as exc:
        raise SystemExit(
            "Using --model-id requires the `modelscope` package. "
            "Install it with `python -m pip install modelscope`."
        ) from exc

    download_kwargs: dict[str, str] = {"model_id": args.model_id}
    if args.model_revision:
        download_kwargs["revision"] = args.model_revision
    if args.model_cache_dir:
        download_kwargs["cache_dir"] = args.model_cache_dir
    return snapshot_download(**download_kwargs)


def main() -> None:
    args = parse_args()
    args.model_path = resolve_model_path(args)
    command = build_command(args)
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
