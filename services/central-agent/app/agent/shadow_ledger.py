"""MS-06 shadow-eval comparison ledger.

JSONL sidecar next to the ReportStore DB. Not a domain fact store.
Writes only when CENTRAL_AGENTIC_SHADOW_ENABLED is on.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

from ..models import utc_now_iso
from .shadow_eval import shadow_agentic_enabled

LEDGER_SUFFIX: Final = ".shadow-eval.jsonl"


def ledger_path_for_store(store: Any) -> Path | None:
    db_path = getattr(store, "db_path", None)
    if db_path is None:
        return None
    return Path(db_path).with_suffix(LEDGER_SUFFIX)


def record_shadow_eval(
    store: Any,
    case_id: str,
    shadow_eval: dict[str, Any],
) -> Path | None:
    """Append one shadow-eval record. No-op when disabled or store has no path."""
    if not shadow_agentic_enabled() or not case_id or not shadow_eval:
        return None
    path = ledger_path_for_store(store)
    if path is None:
        return None
    record = {
        "case_id": case_id,
        "recorded_at": utc_now_iso(),
        "frame_hash": shadow_eval.get("frame_hash"),
        "frame_compiler_version": shadow_eval.get("frame_compiler_version"),
        "terminal_category": shadow_eval.get("terminal_category"),
        "mechanics_passed": (shadow_eval.get("mechanics") or {}).get("passed"),
        "shadow": True,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    return path


def list_shadow_evals(store: Any, case_id: str) -> list[dict[str, Any]]:
    path = ledger_path_for_store(store)
    if path is None or not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("case_id") == case_id:
            records.append(item)
    return records


def compare_shadow_evals(
    left: dict[str, Any],
    right: dict[str, Any],
) -> dict[str, Any]:
    """Compare two ledger records. Does not interpret model quality."""
    return {
        "same_case": left.get("case_id") == right.get("case_id"),
        "same_frame_hash": left.get("frame_hash") == right.get("frame_hash"),
        "same_terminal": left.get("terminal_category") == right.get("terminal_category"),
        "same_mechanics_passed": left.get("mechanics_passed") == right.get("mechanics_passed"),
    }


def summarize_shadow_evals(store: Any, case_id: str) -> dict[str, Any]:
    """First-vs-last report for one case. Incomplete when fewer than two records."""
    records = list_shadow_evals(store, case_id)
    report: dict[str, Any] = {
        "case_id": case_id,
        "shadow": True,
        "record_count": len(records),
        "complete": len(records) >= 2,
    }
    if len(records) < 2:
        report["comparison"] = None
        return report
    first = records[0]
    last = records[-1]
    report["first_recorded_at"] = first.get("recorded_at")
    report["last_recorded_at"] = last.get("recorded_at")
    report["comparison"] = compare_shadow_evals(first, last)
    return report
