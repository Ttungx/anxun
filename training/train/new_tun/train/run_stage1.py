from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


TRAIN_SCRIPT = Path(__file__).resolve().parent / "train_qwen_lora.py"


def build_stage1_command(
    *,
    model_path: str,
    train_file: str,
    output_dir: str,
    max_steps: int,
    num_train_epochs: float,
) -> list[str]:
    return [
        sys.executable,
        str(TRAIN_SCRIPT),
        "--model-path",
        model_path,
        "--train-file",
        train_file,
        "--output-dir",
        output_dir,
        "--task-code",
        "NLP",
        "--max-steps",
        str(max_steps),
        "--num-train-epochs",
        str(num_train_epochs),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run new_tun stage 1.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--train-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--num-train-epochs", type=float, default=1.0)
    args = parser.parse_args()

    command = build_stage1_command(
        model_path=args.model_path,
        train_file=args.train_file,
        output_dir=args.output_dir,
        max_steps=args.max_steps,
        num_train_epochs=args.num_train_epochs,
    )
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
