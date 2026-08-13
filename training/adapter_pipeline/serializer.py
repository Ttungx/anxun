from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
from typing import Any, Mapping


SYSTEM_PROMPT = "You are a network traffic classifier. Return JSON only."

# Official MiniCPM5 training-only template. Never persist it into adapter artifacts.
TRAIN_CHAT_TEMPLATE_PATH = Path(__file__).parent / "configs" / "minicpm5_train_chat_template.jinja"
TRAIN_CHAT_TEMPLATE = TRAIN_CHAT_TEMPLATE_PATH.read_text(encoding="utf-8")


_RUNTIME_CONTRACT_MODULE = "_tanwei_edge_classification_contract"


def _load_runtime_contract() -> ModuleType:
    repo_root = Path(__file__).resolve().parents[2]
    module_path = repo_root / "services" / "edge-agent" / "app" / "classification_contract.py"
    cached = sys.modules.get(_RUNTIME_CONTRACT_MODULE)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(_RUNTIME_CONTRACT_MODULE, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load runtime classification contract: {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_RUNTIME_CONTRACT_MODULE] = module
    spec.loader.exec_module(module)
    return module


def build_runtime_user_prompt(flow_text: str, five_tuple: Mapping[str, Any]) -> str:
    contract = _load_runtime_contract()

    prompt = contract.build_classification_prompt(flow_text=flow_text, five_tuple=dict(five_tuple))
    prompt, _ = contract.truncate_classification_prompt(
        prompt,
        contract.DEFAULT_CLASSIFICATION_PROMPT_TOKEN_BUDGET,
    )
    return prompt


def build_training_messages(record: Mapping[str, Any]) -> list[dict[str, str]]:
    flow_text = record.get("flow_text")
    five_tuple = record.get("five_tuple")
    if isinstance(flow_text, str) and isinstance(five_tuple, Mapping):
        user_prompt = build_runtime_user_prompt(flow_text, five_tuple)
    else:
        instruction = str(record.get("instruction", "")).strip()
        context = str(record.get("input", "")).strip()
        user_prompt = instruction if not context else f"{instruction}\n\nContext:\n{context}"
    output = record.get("output")
    assistant = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
        {"role": "assistant", "content": assistant},
    ]
