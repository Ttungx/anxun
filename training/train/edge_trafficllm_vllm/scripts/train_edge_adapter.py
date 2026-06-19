from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]
NEW_TUN_TRAIN = REPO_ROOT / "training/train/new_tun/train/train_qwen_lora.py"


def build_stage2_command(
    *,
    model_path: str,
    train_file: str,
    validation_file: str = "",
    stage1_adapter: str,
    output_dir: str,
    resume_from_checkpoint: str = "",
    max_length: int | None = None,
    max_steps: int | None = None,
    num_train_epochs: float | None = None,
    per_device_train_batch_size: int | None = None,
    per_device_eval_batch_size: int | None = None,
    gradient_accumulation_steps: int | None = None,
    logging_steps: int | None = None,
    save_steps: int | None = None,
    eval_steps: int | None = None,
    gradient_checkpointing: bool | None = None,
) -> list[str]:
    command = [
        sys.executable,
        str(NEW_TUN_TRAIN),
        "--model-path",
        model_path,
        "--train-file",
        train_file,
        "--adapter-path",
        stage1_adapter,
        "--output-dir",
        output_dir,
        "--task-name",
        "edge_trafficllm_contract",
    ]
    if validation_file:
        command.extend(["--validation-file", validation_file])
    if resume_from_checkpoint:
        command.extend(["--resume-from-checkpoint", resume_from_checkpoint])
    if max_length is not None:
        command.extend(["--max-length", str(max_length)])
    if max_steps is not None:
        command.extend(["--max-steps", str(max_steps)])
    if num_train_epochs is not None:
        command.extend(["--num-train-epochs", str(num_train_epochs)])
    if per_device_train_batch_size is not None:
        command.extend(["--per-device-train-batch-size", str(per_device_train_batch_size)])
    if per_device_eval_batch_size is not None:
        command.extend(["--per-device-eval-batch-size", str(per_device_eval_batch_size)])
    if gradient_accumulation_steps is not None:
        command.extend(["--gradient-accumulation-steps", str(gradient_accumulation_steps)])
    if logging_steps is not None:
        command.extend(["--logging-steps", str(logging_steps)])
    if save_steps is not None:
        command.extend(["--save-steps", str(save_steps)])
    if eval_steps is not None:
        command.extend(["--eval-steps", str(eval_steps)])
    if gradient_checkpointing is not None:
        command.append("--gradient-checkpointing" if gradient_checkpointing else "--no-gradient-checkpointing")
    return command


def main() -> None:
    parser = argparse.ArgumentParser(description="Run contract-aligned adapter training.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--train-file", required=True)
    parser.add_argument("--validation-file", default="")
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resume-from-checkpoint", default="")
    parser.add_argument("--max-length", type=int)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--num-train-epochs", type=float)
    parser.add_argument("--per-device-train-batch-size", type=int)
    parser.add_argument("--per-device-eval-batch-size", type=int)
    parser.add_argument("--gradient-accumulation-steps", type=int)
    parser.add_argument("--logging-steps", type=int)
    parser.add_argument("--save-steps", type=int)
    parser.add_argument("--eval-steps", type=int)
    parser.add_argument("--gradient-checkpointing", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--disable-eval", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    command = build_stage2_command(
        model_path=args.model_path,
        train_file=args.train_file,
        validation_file="" if args.disable_eval else args.validation_file,
        stage1_adapter=args.stage1_adapter,
        output_dir=args.output_dir,
        resume_from_checkpoint=args.resume_from_checkpoint,
        max_length=args.max_length,
        max_steps=args.max_steps,
        num_train_epochs=args.num_train_epochs,
        per_device_train_batch_size=args.per_device_train_batch_size,
        per_device_eval_batch_size=args.per_device_eval_batch_size,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        logging_steps=args.logging_steps,
        save_steps=args.save_steps,
        eval_steps=None if args.disable_eval else args.eval_steps,
        gradient_checkpointing=args.gradient_checkpointing,
    )
    if args.dry_run:
        print(" ".join(command))
        return
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
