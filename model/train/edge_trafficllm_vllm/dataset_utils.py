from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_plan(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] == "[":
        payload = json.loads(text)
        return payload if isinstance(payload, list) else [payload]
    if text[0] == "{":
        try:
            payload = json.loads(text)
            return payload if isinstance(payload, list) else [payload]
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
    raise ValueError(f"Unsupported dataset format: {path}")


def map_label(dataset_name: str, raw_label: str, plan: dict[str, Any]) -> str:
    dataset = plan["datasets"][dataset_name]
    if "label_map" in dataset and raw_label in dataset["label_map"]:
        return dataset["label_map"][raw_label]
    if dataset.get("map_all_labels_to"):
        return dataset["map_all_labels_to"]
    return dataset.get("default_label", "Suspicious")


def build_training_record(dataset_name: str, raw_record: dict[str, Any], mapped_label: str) -> dict[str, str]:
    output = {
        "label": mapped_label,
        "confidence": 0.9 if mapped_label != "Suspicious" else 0.6,
        "rationale": f"{dataset_name} mapped to {mapped_label}",
        "evidence_signals": [f"source_dataset={dataset_name}"],
    }
    return {
        "instruction": str(raw_record["instruction"]).strip(),
        "input": str(raw_record.get("input", "")).strip(),
        "output": json.dumps(output, ensure_ascii=False),
    }
