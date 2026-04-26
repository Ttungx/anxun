from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import httpx

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from model.train.edge_trafficllm_vllm.evaluation_utils import score_predictions


def _build_prompt(record: dict[str, str]) -> str:
    instruction = str(record.get("instruction", "")).strip()
    context = str(record.get("input", "")).strip()
    if not context:
        return instruction
    return f"{instruction}\n\nContext:\n{context}"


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

    expected: list[str] = []
    predicted: list[str] = []
    contract_ok: list[bool] = []

    with httpx.Client(timeout=60.0) as client:
        for row in rows:
            gold = json.loads(row["output"])
            expected.append(str(gold["label"]))
            response = client.post(
                f"{args.base_url.rstrip('/')}/v1/chat/completions",
                json={
                    "model": args.model,
                    "messages": [{"role": "user", "content": _build_prompt(row)}],
                    "max_tokens": 256,
                    "temperature": 0,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                parsed = {}
            predicted.append(str(parsed.get("label", "Suspicious")))
            contract_ok.append(
                isinstance(parsed.get("evidence_signals"), list)
                and isinstance(parsed.get("rationale"), str)
                and parsed.get("label") is not None
            )

    metrics = score_predictions(expected=expected, predicted=predicted, contract_ok=contract_ok)
    Path(args.report_file).write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
