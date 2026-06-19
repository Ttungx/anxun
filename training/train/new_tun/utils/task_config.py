from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ANALYSIS_TASK_CODES = (
    "MTD",
    "BND",
    "MDD",
    "WAD",
    "AAD",
    "EVD",
    "TBD",
    "EAC",
    "WF",
    "CD",
)


def _config_root(file_path: Path) -> Path:
    resolved = file_path.resolve()
    if len(resolved.parents) >= 3:
        return resolved.parents[2]
    return resolved.parent


def _resolve_task_file(raw_path: str, config_root: Path) -> str:
    if not raw_path:
        return raw_path
    path = Path(raw_path)
    if path.is_absolute():
        return str(path)
    return str((config_root / path).resolve())


def load_task_configs(path: Path | str) -> dict[str, dict[str, Any]]:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    tasks = payload["tasks"]
    if "NLP" not in tasks:
        raise ValueError("tasks.json must include NLP stage-1 metadata")

    for code in ANALYSIS_TASK_CODES:
        if code not in tasks:
            raise ValueError(f"Missing analysis task config: {code}")

    config_root = _config_root(file_path)
    for task_config in tasks.values():
        for key in ("train_file", "label_file"):
            task_config[key] = _resolve_task_file(str(task_config.get(key, "")), config_root)

    return tasks
