from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from new_tun.infer.format_output import normalize_result
from new_tun.infer.router import choose_task_code
from new_tun.utils.registry import read_registry, resolve_adapter_path
from new_tun.utils.task_config import load_task_configs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Single-entry agent runtime for new_tun.")
    parser.add_argument("--registry-config", required=True)
    parser.add_argument("--input-text", required=True)
    parser.add_argument("--tasks-config", default="new_tun/config/tasks.json")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    registry_path = Path(args.registry_config).resolve()
    registry = read_registry(registry_path)
    tasks = load_task_configs(Path(args.tasks_config))

    task_code, confidence = choose_task_code(args.input_text)
    adapter_value = registry["adapter_set"].get(task_code, registry["adapter_set"].get("NLP", ""))
    adapter_path = resolve_adapter_path(registry_path.parent, adapter_value)
    result = normalize_result(
        task_code=task_code,
        task_name=tasks[task_code]["task_name"],
        abnormal_type=task_code,
        confidence=confidence,
        evidence=[f"adapter={adapter_path.name}", "router-selected task"],
        summary=f"Traffic routed to {task_code}",
        next_action="review the routed task result",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
