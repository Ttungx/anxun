from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.context_compiler import compile_context_frame, context_shadow_enabled  # noqa: E402
from app.context_jit import (  # noqa: E402
    ITEM_SENSITIVITY_INTERNAL,
    ITEM_SENSITIVITY_RESTRICTED,
    ITEM_TRUST_STORE,
    JIT_COMPILER_VERSION,
    _stamp_item_contract,
    compile_jit_context_frame,
)
from app.context_schema import ContextFrame, EvidenceRef, OmissionRecord  # noqa: E402
from app.storage import ReportStore  # noqa: E402


def _iso(minutes_ago: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(
        timespec="microseconds"
    )


def _event_payload(*, event_id: str, host_id: str = "host-jit") -> dict:
    return {
        "event_id": event_id,
        "edge_id": "edge-a",
        "flow_id": f"flow-{event_id}",
        "session_id": f"session-{event_id}",
        "reported_at": _iso(),
        "event": {
            "identity": {"host_id": host_id, "event_id": event_id},
            "flow_summary": {"protocol": "TCP", "dst_port": 443, "dst_ip": "1.2.3.4"},
            "edge_assessment": {"edge_label": "C2 Beacon", "edge_confidence": 0.8},
            "lightweight_evidence": {"iocs": []},
            "retrieval_handle": {"evidence_id": f"evidence-{event_id}"},
        },
    }


@pytest.fixture
def store(tmp_path: Path) -> Iterator[ReportStore]:
    db_path = tmp_path / "central.db"
    previous = os.environ.get("CENTRAL_AGENT_DB_PATH")
    os.environ["CENTRAL_AGENT_DB_PATH"] = str(db_path)
    report_store = ReportStore(str(db_path))
    report_store.initialize()
    yield report_store
    if previous is None:
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
    else:
        os.environ["CENTRAL_AGENT_DB_PATH"] = previous


def _seed_case(store: ReportStore, *, notes: int = 8) -> str:
    stored = store.insert_event(_event_payload(event_id="event-jit"))
    case_id = stored["case_id"]
    for index in range(notes):
        store.append_timeline_entry(
            case_id,
            "observation_note",
            {"note": f"note-{index}", "index": index},
        )
    return case_id


def _timeline_items(frame) -> list[dict]:
    return [item for item in frame.items if item["kind"] == "timeline"]


def test_jit_same_store_is_reconstructible(store: ReportStore) -> None:
    case_id = _seed_case(store)
    _, frame_a = compile_jit_context_frame(store, case_id, timeline_limit=6)
    _, frame_b = compile_jit_context_frame(store, case_id, timeline_limit=6)
    assert frame_a.compiler_hash == frame_b.compiler_hash
    assert frame_a.compiler_hash


def test_jit_hash_changes_when_store_gains_timeline(store: ReportStore) -> None:
    case_id = _seed_case(store, notes=3)
    _, before = compile_jit_context_frame(store, case_id, timeline_limit=20)
    store.append_timeline_entry(case_id, "observation_note", {"note": "extra"})
    _, after = compile_jit_context_frame(store, case_id, timeline_limit=20)
    assert after.compiler_hash != before.compiler_hash


def test_jit_larger_limit_includes_more_timeline_than_default(store: ReportStore) -> None:
    case_id = _seed_case(store, notes=12)
    _, default_frame = compile_context_frame(store, case_id)
    _, expanded = compile_jit_context_frame(store, case_id, timeline_limit=4)
    _, wider = compile_jit_context_frame(store, case_id, timeline_limit=10)
    assert len(_timeline_items(expanded)) <= 4
    assert len(_timeline_items(wider)) > len(_timeline_items(expanded))
    assert default_frame.budget["compiler_version"] != JIT_COMPILER_VERSION


def test_jit_frame_stays_shadow_and_read_only(store: ReportStore) -> None:
    case_id = _seed_case(store, notes=1)
    bundle, frame = compile_jit_context_frame(store, case_id, timeline_limit=5)
    assert frame.shadow is True
    assert frame.read_only is True
    assert frame.compiler_version == JIT_COMPILER_VERSION
    assert frame.budget["expand_axis"] == "timeline"
    assert frame.budget["requested_timeline_limit"] == 5
    assert frame.budget["filled_timeline_count"] == len(bundle.recent_timeline)
    assert context_shadow_enabled() is False


def test_omitted_paths_mark_item_restricted() -> None:
    frame = ContextFrame(objective="o", intent="i", case_id="c")
    frame.items = [{"item_id": "current_event", "kind": "event", "data": {}}]
    frame.reference_map = {
        "current_event": EvidenceRef(
            source_type="event",
            source_id="e",
            path="current_event",
            case_id="c",
            completeness="partial",
        )
    }
    frame.omission_records = [
        OmissionRecord(path="current_event.payload_hex", reason="denied_raw_or_secret_field")
    ]
    _stamp_item_contract(frame)
    assert frame.items[0]["sensitivity"] == ITEM_SENSITIVITY_RESTRICTED
    assert frame.items[0]["trust"] == ITEM_TRUST_STORE


def test_jit_items_carry_trust_sensitivity_completeness(store: ReportStore) -> None:
    case_id = _seed_case(store, notes=2)
    _, frame = compile_jit_context_frame(store, case_id, timeline_limit=20)
    for item in frame.items:
        assert item["item_id"] in frame.reference_map
        assert item["trust"] == ITEM_TRUST_STORE
        assert item["sensitivity"] in {
            ITEM_SENSITIVITY_INTERNAL,
            ITEM_SENSITIVITY_RESTRICTED,
        }
        assert item["completeness"]


def test_jit_compile_does_not_write_store(store: ReportStore) -> None:
    case_id = _seed_case(store, notes=2)
    before = store.list_case_timeline(case_id, limit=50)
    compile_jit_context_frame(store, case_id, timeline_limit=8)
    after = store.list_case_timeline(case_id, limit=50)
    assert [entry.get("created_at") for entry in after] == [
        entry.get("created_at") for entry in before
    ]
