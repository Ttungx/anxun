from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.discriminative_adapter import run_discriminative_training


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a bounded MiniCPM5 LoRA classification adapter")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resume-from-checkpoint")
    parser.add_argument("--initial-adapter-path")
    parser.add_argument("--allow-local-optimizer", action="store_true")
    args = parser.parse_args()
    report = run_discriminative_training(
        profile_path=Path(args.profile).resolve(),
        task_path=Path(args.task_config).resolve(),
        prepared_dir=Path(args.prepared_dir).resolve(),
        model_path=Path(args.model_path).resolve(),
        output_dir=Path(args.output_dir).resolve(),
        allow_local_optimizer=args.allow_local_optimizer,
        resume_from_checkpoint=args.resume_from_checkpoint,
        initial_adapter_path=(
            Path(args.initial_adapter_path).resolve() if args.initial_adapter_path else None
        ),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
