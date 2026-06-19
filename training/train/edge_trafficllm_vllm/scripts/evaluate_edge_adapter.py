from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import sys

import httpx

REPO_ROOT = Path(__file__).resolve().parents[4]
EDGE_AGENT_ROOT = REPO_ROOT / "services" / "edge-agent"
for path in (REPO_ROOT, EDGE_AGENT_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from training.train.edge_trafficllm_vllm.evaluation_utils import score_predictions
from training.train.edge_trafficllm_vllm.dataset_utils import extract_runtime_metadata

SYSTEM_PROMPT = "You are a network traffic classifier. Return JSON only."
DEFAULT_MAX_TOKEN_LENGTH = 690
RUNTIME_MAX_OUTPUT_TOKENS = 96
GuardrailPolicy = None
OpenAICompatibleModelClient = None
TrafficTokenizer = None
apply_guardrails = None


def _build_prompt(record: dict[str, str]) -> str:
    instruction = str(record.get("instruction", "")).strip()
    context = str(record.get("input", "")).strip()
    if not context:
        return instruction
    return f"{instruction}\n\nContext:\n{context}"


def _resolve_runtime_components() -> tuple[type, type, object, type]:
    global GuardrailPolicy
    global OpenAICompatibleModelClient
    global TrafficTokenizer
    global apply_guardrails

    if GuardrailPolicy is None:
        from app.classification_guardrail_policy import GuardrailPolicy as _GuardrailPolicy

        GuardrailPolicy = _GuardrailPolicy
    if OpenAICompatibleModelClient is None:
        from app.classification_model_client import OpenAICompatibleModelClient as _OpenAICompatibleModelClient

        OpenAICompatibleModelClient = _OpenAICompatibleModelClient
    if TrafficTokenizer is None:
        from app.traffic_tokenizer import TrafficTokenizer as _TrafficTokenizer

        TrafficTokenizer = _TrafficTokenizer
    if apply_guardrails is None:
        from app.classification_guardrails import apply_guardrails as _apply_guardrails

        apply_guardrails = _apply_guardrails

    return GuardrailPolicy, OpenAICompatibleModelClient, apply_guardrails, TrafficTokenizer


def _build_runtime_prompt(tokenizer: object, row: dict) -> tuple[str, str]:
    flow_text = row.get("flow_text")
    five_tuple = row.get("five_tuple")
    if isinstance(flow_text, str) and isinstance(five_tuple, dict):
        prompt, _, _ = tokenizer.tokenize_flow(flow_text=flow_text, five_tuple=five_tuple)
        return "runtime_contract", prompt
    return "training_record", _build_prompt(row)


def _maybe_apply_guardrails(
    *,
    row: dict,
    classification: dict,
    policy: object,
    guardrail_func: object,
) -> dict:
    flow = row.get("guardrail_flow") or row.get("flow")
    if not isinstance(flow, dict):
        return classification

    return guardrail_func(
        flow=flow,
        classification=classification,
        svm_confidence=row.get("svm_confidence"),
        policy=policy,
    )


async def _evaluate_rows(*, rows: list[dict], base_url: str, model: str) -> dict[str, object]:
    expected: list[str] = []
    predicted: list[str] = []
    contract_ok: list[bool] = []
    parse_statuses: list[str] = []
    prompt_modes: list[str] = []
    guardrail_adjusted_count = 0

    guardrail_policy_cls, model_client_cls, guardrail_func, tokenizer_cls = _resolve_runtime_components()
    tokenizer = tokenizer_cls(
        max_token_length=int(os.environ.get("MAX_TOKEN_LENGTH", str(DEFAULT_MAX_TOKEN_LENGTH)))
    )
    guardrail_policy = guardrail_policy_cls.from_env()
    model_client = model_client_cls(
        base_url=base_url,
        model_name=model,
        api_key=os.environ.get("CLASSIFICATION_API_KEY", "").strip() or None,
        timeout_seconds=60.0,
    )

    for row in rows:
        gold = json.loads(row["output"])
        expected.append(str(gold["label"]))

        runtime_metadata = extract_runtime_metadata(row)
        runtime_row = {**row, **runtime_metadata} if runtime_metadata else row

        prompt_mode, user_prompt = _build_runtime_prompt(tokenizer, runtime_row)
        prompt_modes.append(prompt_mode)
        content = await model_client.classify(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            adapter_name=model,
            max_tokens=RUNTIME_MAX_OUTPUT_TOKENS,
        )

        classification = tokenizer.parse_llm_response(content)
        parse_status = str(classification.get("parse_status", "parse_failed"))
        parse_statuses.append(parse_status)
        contract_ok.append(parse_status == "ok")

        final_classification = _maybe_apply_guardrails(
            row=runtime_row,
            classification=classification,
            policy=guardrail_policy,
            guardrail_func=guardrail_func,
        )
        if final_classification.get("guardrail_adjusted"):
            guardrail_adjusted_count += 1

        predicted.append(str(final_classification.get("final_label", "Suspicious")))

    metrics = score_predictions(expected=expected, predicted=predicted, contract_ok=contract_ok)
    metrics.update(
        {
            "model": model,
            "parse_status_counts": dict(Counter(parse_statuses)),
            "prompt_mode_counts": dict(Counter(prompt_modes)),
            "guardrail_adjusted_count": guardrail_adjusted_count,
        }
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate adapter predictions against contract labels.")
    parser.add_argument("--eval-file", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in Path(args.eval_file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    metrics = asyncio.run(_evaluate_rows(rows=rows, base_url=args.base_url, model=args.model))
    Path(args.report_file).write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
