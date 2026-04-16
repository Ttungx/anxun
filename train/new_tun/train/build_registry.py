from __future__ import annotations

import argparse
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from new_tun.utils.registry import build_registry_dict, write_registry


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the new_tun adapter registry.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--registry-path", required=True)
    parser.add_argument("--task-adapter", nargs=2, action="append", default=[])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    task_adapters = {code: path for code, path in args.task_adapter}
    payload = build_registry_dict(
        base_model=args.model_path,
        stage1_adapter=args.stage1_adapter,
        task_adapters=task_adapters,
    )
    write_registry(Path(args.registry_path), payload)


if __name__ == "__main__":
    main()
