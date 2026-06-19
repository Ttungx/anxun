from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
CENTRAL_AGENT_DIR = REPO_ROOT / "services" / "central-agent"
if str(CENTRAL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(CENTRAL_AGENT_DIR))

from app.storage import ReportStore


DEFAULT_DB_PATH = REPO_ROOT / "services" / "central-agent" / "data" / "central-agent.db"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "training" / "train" / "edge_trafficllm_vllm" / "data" / "human_corrections"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export central-agent corrections into training JSONL files."
    )
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--limit", type=int, default=500)
    return parser.parse_args()


def _format_five_tuple(five_tuple: dict[str, Any]) -> str:
    return ", ".join(
        [
            f"src_ip={five_tuple.get('src_ip', 'unknown')}",
            f"dst_ip={five_tuple.get('dst_ip', 'unknown')}",
            f"src_port={five_tuple.get('src_port', 'unknown')}",
            f"dst_port={five_tuple.get('dst_port', 'unknown')}",
            f"protocol={five_tuple.get('protocol', 'unknown')}",
        ]
    )


def _latest_context_entry(
    timeline: list[dict[str, Any]],
    *,
    event_id: str,
) -> tuple[str | None, dict[str, Any]]:
    for item in reversed(timeline):
        if item.get("entry_type") not in {"context_attached", "context_requested"}:
            continue
        payload = item.get("payload")
        if not isinstance(payload, dict) or payload.get("event_id") != event_id:
            continue
        context = payload.get("context")
        if isinstance(context, dict):
            return _normalize_text(payload.get("level")), dict(context)
        response = payload.get("response")
        if isinstance(response, dict):
            return _normalize_text(payload.get("level")), dict(response)
    return None, {}


def _normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _build_training_row(
    correction: dict[str, Any],
    *,
    event: dict[str, Any] | None,
    context_level: str | None,
    context_payload: dict[str, Any],
) -> dict[str, Any]:
    event_payload = event.get("event", {}) if isinstance(event, dict) else {}
    flow_summary = event_payload.get("flow_summary", {})
    five_tuple = flow_summary.get("five_tuple", {}) if isinstance(flow_summary, dict) else {}
    if not isinstance(five_tuple, dict):
        five_tuple = {}

    instruction_lines = [
        "Human analyst correction for edge traffic classification.",
        f"Case ID: {correction['case_id']}",
        f"Edge ID: {correction['edge_id']}",
        f"Edge label: {correction['edge_label']}",
        f"Corrected label: {correction['central_label']}",
    ]
    if five_tuple:
        instruction_lines.append(f"Flow tuple: {_format_five_tuple(five_tuple)}")
    if correction.get("correction_reason"):
        instruction_lines.append(f"Reason: {correction['correction_reason']}")

    input_payload = {
        "initial_evidence_summary": correction.get("initial_evidence_summary", {}),
        "retrieved_context_summary": correction.get("retrieved_context_summary", {}),
        "context_payload": context_payload,
    }
    evidence_signals = [
        "source_dataset=human_corrections",
        f"edge_id={correction['edge_id']}",
        f"edge_label={correction['edge_label']}",
        f"review_status={correction['review_status']}",
    ]
    review_notes = _normalize_text(correction.get("review_notes"))
    if review_notes:
        evidence_signals.append(f"review_notes={review_notes}")
    if context_level:
        evidence_signals.append(f"context_level={context_level}")

    output_payload = {
        "label": correction["central_label"],
        "confidence": correction.get("central_confidence") or 1.0,
        "rationale": correction["correction_reason"],
        "evidence_signals": evidence_signals,
    }
    row: dict[str, Any] = {
        "instruction": "\n".join(instruction_lines),
        "input": json.dumps(input_payload, ensure_ascii=False, sort_keys=True),
        "output": json.dumps(output_payload, ensure_ascii=False),
    }
    if five_tuple:
        row["five_tuple"] = five_tuple
        row["flow_text"] = _format_five_tuple(five_tuple)
        row["flow"] = {
            "five_tuple": five_tuple,
            "flow_metadata": {
                "source": "human_correction_export",
                "case_id": correction["case_id"],
                "event_id": correction["event_id"],
            },
        }
    return row


def export_corrections_to_training(
    *,
    db_path: str | Path = DEFAULT_DB_PATH,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    limit: int = 500,
) -> dict[str, Any]:
    store = ReportStore(str(db_path))
    corrections = store.list_corrections(limit=limit)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    train_rows: list[dict[str, Any]] = []
    label_counts: dict[str, int] = {}
    for correction in corrections:
        events = store.list_case_events(correction["case_id"], limit=200)
        event = next(
            (item for item in events if item.get("event_id") == correction["event_id"]),
            None,
        )
        timeline = store.list_case_timeline(correction["case_id"], limit=200)
        context_level, context_payload = _latest_context_entry(
            timeline,
            event_id=correction["event_id"],
        )
        retrieved_context_summary = correction.get("retrieved_context_summary", {})
        if isinstance(retrieved_context_summary, dict):
            context_payload = {
                **context_payload,
                **retrieved_context_summary,
            }
            context_level = context_level or _normalize_text(retrieved_context_summary.get("level"))
        row = _build_training_row(
            correction,
            event=event,
            context_level=context_level,
            context_payload=context_payload,
        )
        train_rows.append(row)
        label = correction["central_label"]
        label_counts[label] = label_counts.get(label, 0) + 1

    (output_path / "train.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in train_rows),
        encoding="utf-8",
    )
    (output_path / "eval.jsonl").write_text("", encoding="utf-8")

    manifest = {
        "profile": "human_corrections",
        "train_count": len(train_rows),
        "eval_count": 0,
        "labels": label_counts,
        "source_db_path": str(Path(db_path)),
    }
    (output_path / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    args = parse_args()
    export_corrections_to_training(
        db_path=args.db_path,
        output_dir=args.output_dir,
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
