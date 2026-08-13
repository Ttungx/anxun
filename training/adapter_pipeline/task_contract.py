from __future__ import annotations

import json
import re
from typing import Any, Mapping


TASK_SYSTEM_PROMPT = (
    "You classify one declared network-traffic task. "
    "Return exactly one JSON object with task_id, raw_label, and abstain."
)


def build_task_messages(row: Mapping[str, Any]) -> list[dict[str, str]]:
    task_id = str(row["target"]["task_id"])
    llm_view = str(row["llm_view"])
    allowed_labels = tuple(str(label) for label in row["allowed_labels"])
    if not allowed_labels:
        raise ValueError("Task messages require a non-empty frozen label ontology")
    target = row["target"]
    output = {
        "task_id": task_id,
        "raw_label": str(target["raw_label"]),
        "abstain": bool(target["abstain"]),
    }
    return [
        {"role": "system", "content": TASK_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Task: {task_id}\n"
                f"Allowed raw_label values: {', '.join(allowed_labels)}\n"
                f"Canonical traffic observation:\n{llm_view}"
            ),
        },
        {
            "role": "assistant",
            "content": json.dumps(output, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        },
    ]


def validate_task_target(target: Mapping[str, Any], *, task_id: str, allowed_labels: frozenset[str]) -> None:
    if set(target) != {"task_id", "raw_label", "abstain"}:
        raise ValueError("Task target must contain only task_id, raw_label and abstain")
    if str(target["task_id"]) != task_id:
        raise ValueError("Task target task_id mismatch")
    if not isinstance(target["abstain"], bool):
        raise ValueError("Task target abstain must be boolean")
    raw_label = str(target["raw_label"])
    if target["abstain"]:
        if raw_label:
            raise ValueError("Abstaining target must use an empty raw_label")
    elif raw_label not in allowed_labels:
        raise ValueError(f"Task target label outside ontology: {raw_label!r}")


def parse_task_prediction(
    content: str,
    *,
    task_id: str,
    allowed_labels: frozenset[str],
) -> dict[str, Any]:
    text = str(content).strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("ModelPrediction is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("ModelPrediction must be a JSON object")
    validate_task_target(payload, task_id=task_id, allowed_labels=allowed_labels)
    return {
        "task_id": str(payload["task_id"]),
        "raw_label": str(payload["raw_label"]),
        "abstain": bool(payload["abstain"]),
    }
