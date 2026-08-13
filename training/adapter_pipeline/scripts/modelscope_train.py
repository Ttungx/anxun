from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare and run the bounded ModelScope A10 MiniCPM5 profile.")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--run-root", "--work-dir", dest="run_root", required=True)
    parser.add_argument("--resume-from-checkpoint")
    parser.add_argument("--quota-hours-remaining", required=True, type=float)
    args = parser.parse_args()
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))

    scripts = Path(__file__).resolve().parent
    work_dir = Path(args.run_root).resolve()
    prepared = Path(args.prepared_dir).resolve()
    output = work_dir / "run"
    subprocess.run(
        [
            sys.executable,
            str(scripts / "preflight.py"),
            "--profile",
            args.profile,
            "--prepared-dir",
            str(prepared),
            "--model-path",
            args.model_path,
            "--report-file",
            str(work_dir / "preflight.json"),
            "--load-model",
            "--quota-hours-remaining",
            str(args.quota_hours_remaining),
        ],
        check=True,
    )
    command = [
        sys.executable,
        str(scripts / "train_adapter.py"),
        "--profile",
        args.profile,
        "--prepared-dir",
        str(prepared),
        "--model-path",
        args.model_path,
        "--output-dir",
        str(output),
    ]
    if args.resume_from_checkpoint:
        command.extend(["--resume-from-checkpoint", args.resume_from_checkpoint])
    subprocess.run(
        [
            sys.executable,
            str(scripts / "evaluate_transformers.py"),
            "--model-path",
            args.model_path,
            "--eval-file",
            str(prepared / "validation.jsonl"),
            "--task-config",
            args.task_config,
            "--report-file",
            str(work_dir / "base_evaluation.json"),
            "--max-rows",
            str(profile.get("evaluation_max_rows", 16)),
        ],
        check=True,
    )
    subprocess.run(command, check=True)
    subprocess.run(
        [
            sys.executable,
            str(scripts / "evaluate_transformers.py"),
            "--model-path",
            args.model_path,
            "--adapter-path",
            str(output / "adapter_final"),
            "--eval-file",
            str(prepared / "validation.jsonl"),
            "--task-config",
            args.task_config,
            "--report-file",
            str(work_dir / "evaluation.json"),
            "--max-rows",
            str(profile.get("evaluation_max_rows", 16)),
        ],
        check=True,
    )
    receipt_command = [
        sys.executable,
        str(scripts / "validate_run_receipt.py"),
        "--run-root",
        str(work_dir),
        "--report-file",
        str(work_dir / "run_receipt.json"),
    ]
    if args.resume_from_checkpoint:
        receipt_command.append("--require-resume")
    subprocess.run(receipt_command, check=True)
    subprocess.run(
        [
            sys.executable,
            str(scripts / "validate_adapter_artifact.py"),
            "--model-path",
            args.model_path,
            "--adapter-path",
            str(output / "adapter_final"),
            "--prepared-dir",
            str(prepared),
            "--report-file",
            str(work_dir / "adapter_validation.json"),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
