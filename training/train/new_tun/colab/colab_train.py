from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
TRAIN_ROOT = PACKAGE_ROOT / "train"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Colab launcher for new_tun.")
    parser.add_argument("--mode", choices=["stage1", "stage2-task", "stage2-all"], required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--instruction-file", default="")
    parser.add_argument("--traffic-file", default="")
    parser.add_argument("--tasks-config", default="new_tun/config/tasks.json")
    parser.add_argument("--stage1-output", default="outputs/qwen3.5-traffic-instruction")
    parser.add_argument("--outputs-root", default="outputs")
    parser.add_argument("--task-code", default="")
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--num-train-epochs", type=float, default=1.0)
    return parser.parse_args()


def build_command(args: argparse.Namespace) -> list[str]:
    if args.mode == "stage1":
        if not args.instruction_file:
            raise ValueError("stage1 mode requires --instruction-file")
        return [
            sys.executable,
            str(TRAIN_ROOT / "run_stage1.py"),
            "--model-path",
            args.model_path,
            "--train-file",
            args.instruction_file,
            "--output-dir",
            args.stage1_output,
            "--max-steps",
            str(args.max_steps),
            "--num-train-epochs",
            str(args.num_train_epochs),
        ]

    if args.mode == "stage2-task":
        if not args.traffic_file:
            raise ValueError("stage2-task mode requires --traffic-file")
        if not args.task_code:
            raise ValueError("stage2-task mode requires --task-code")
        return [
            sys.executable,
            str(TRAIN_ROOT / "run_stage2_task.py"),
            "--model-path",
            args.model_path,
            "--train-file",
            args.traffic_file,
            "--stage1-adapter",
            args.stage1_output,
            "--output-dir",
            f"{args.outputs_root}/qwen3.5-{args.task_code.lower()}",
            "--task-code",
            args.task_code,
            "--max-steps",
            str(args.max_steps),
            "--num-train-epochs",
            str(args.num_train_epochs),
        ]

    return [
        sys.executable,
        str(TRAIN_ROOT / "run_stage2_all.py"),
        "--model-path",
        args.model_path,
        "--stage1-adapter",
        args.stage1_output,
        "--outputs-root",
        args.outputs_root,
        "--tasks-config",
        args.tasks_config,
        "--max-steps",
        str(args.max_steps),
        "--num-train-epochs",
        str(args.num_train_epochs),
    ]


def main() -> None:
    args = parse_args()
    command = build_command(args)
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
