from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_registry_dict(
    *,
    base_model: str,
    stage1_adapter: str,
    task_adapters: dict[str, str],
) -> dict[str, Any]:
    normalized_task_adapters = {code.upper(): path for code, path in task_adapters.items()}
    adapter_set = {"NLP": stage1_adapter, **normalized_task_adapters}
    return {
        "model_path": base_model,
        "default_adapter": next(iter(normalized_task_adapters.values()), stage1_adapter),
        "adapter_set": adapter_set,
    }


def resolve_adapter_path(registry_dir: Path, value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = (registry_dir / path).resolve()
    return path


def read_registry(path: Path | str) -> dict[str, Any]:
    file_path = Path(path)
    return json.loads(file_path.read_text(encoding="utf-8"))


def write_registry(path: Path | str, payload: dict[str, Any]) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
