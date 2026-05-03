from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]
NEW_TUN_TRAIN = REPO_ROOT / "model/train/new_tun/train/train_qwen_lora.py"


def build_stage2_command(
    *,
    model_path: str,
    train_file: str,
    validation_file: str,
    stage1_adapter: str,
    output_dir: str,
    resume_from_checkpoint: str = "",
) -> list[str]:
    command = [
        sys.executable,
        str(NEW_TUN_TRAIN),
        "--model-path",
        model_path,
        "--train-file",
        train_file,
        "--validation-file",
        validation_file,
        "--adapter-path",
        stage1_adapter,
        "--output-dir",
        output_dir,
        "--task-name",
        "edge_trafficllm_contract",
    ]
    if resume_from_checkpoint:
        command.extend(["--resume-from-checkpoint", resume_from_checkpoint])
    return command


def main() -> None:
    parser = argparse.ArgumentParser(description="Run contract-aligned adapter training.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--train-file", required=True)
    parser.add_argument("--validation-file", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resume-from-checkpoint", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    command = build_stage2_command(
        model_path=args.model_path,
        train_file=args.train_file,
        validation_file=args.validation_file,
        stage1_adapter=args.stage1_adapter,
        output_dir=args.output_dir,
        resume_from_checkpoint=args.resume_from_checkpoint,
    )
    if args.dry_run:
        print(" ".join(command))
        return
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
