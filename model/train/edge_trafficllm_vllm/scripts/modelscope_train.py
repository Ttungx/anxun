from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


TRAIN_WRAPPER = Path(__file__).resolve().parent / "train_edge_adapter.py"


def build_modelscope_command(
    *,
    prepared_dir: str,
    model_path: str,
    stage1_adapter: str,
    output_dir: str,
    resume_from_checkpoint: str = "",
) -> list[str]:
    command = [
        sys.executable,
        str(TRAIN_WRAPPER),
        "--model-path",
        model_path,
        "--train-file",
        str(Path(prepared_dir) / "train.jsonl"),
        "--validation-file",
        str(Path(prepared_dir) / "eval.jsonl"),
        "--stage1-adapter",
        stage1_adapter,
        "--output-dir",
        output_dir,
    ]
    if resume_from_checkpoint:
        command.extend(["--resume-from-checkpoint", resume_from_checkpoint])
    return command


def main() -> None:
    parser = argparse.ArgumentParser(description="ModelScope entrypoint for edge adapter training.")
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resume-from-checkpoint", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    command = build_modelscope_command(
        prepared_dir=args.prepared_dir,
        model_path=args.model_path,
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
