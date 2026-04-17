from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from new_tun.utils.task_config import ANALYSIS_TASK_CODES, load_task_configs


RUN_STAGE2_TASK_SCRIPT = Path(__file__).resolve().parent / "run_stage2_task.py"


def build_stage2_jobs(
    stage1_adapter: str,
    outputs_root: str,
    tasks_config: str | Path = "new_tun/config/tasks.json",
) -> list[dict[str, str]]:
    tasks = load_task_configs(tasks_config)
    jobs: list[dict[str, str]] = []
    for task_code in ANALYSIS_TASK_CODES:
        jobs.append(
            {
                "task_code": task_code,
                "adapter_path": stage1_adapter,
                "train_file": tasks[task_code]["train_file"],
                "output_dir": f"{outputs_root}/qwen3.5-{task_code.lower()}",
            }
        )
    return jobs


def build_stage2_all_command(
    *,
    model_path: str,
    train_file: str,
    stage1_adapter: str,
    output_dir: str,
    task_code: str,
    max_steps: int,
    num_train_epochs: float,
) -> list[str]:
    return [
        sys.executable,
        str(RUN_STAGE2_TASK_SCRIPT),
        "--model-path",
        model_path,
        "--train-file",
        train_file,
        "--stage1-adapter",
        stage1_adapter,
        "--output-dir",
        output_dir,
        "--task-code",
        task_code,
        "--max-steps",
        str(max_steps),
        "--num-train-epochs",
        str(num_train_epochs),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all stage-2 tasks for new_tun.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--outputs-root", required=True)
    parser.add_argument("--tasks-config", default="new_tun/config/tasks.json")
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--num-train-epochs", type=float, default=1.0)
    args = parser.parse_args()

    for job in build_stage2_jobs(args.stage1_adapter, args.outputs_root, args.tasks_config):
        command = build_stage2_all_command(
            model_path=args.model_path,
            train_file=job["train_file"],
            stage1_adapter=job["adapter_path"],
            output_dir=job["output_dir"],
            task_code=job["task_code"],
            max_steps=args.max_steps,
            num_train_epochs=args.num_train_epochs,
        )
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
