from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.agent.runner import CentralAgentRunner  # noqa: E402
from app.agent.shadow_eval import shadow_eval_run  # noqa: E402
from app.agent.shadow_ledger import (  # noqa: E402
    compare_shadow_evals,
    ledger_path_for_store,
    list_shadow_evals,
    record_shadow_eval,
    summarize_shadow_evals,
)
from app.llm_client import ChatResult  # noqa: E402
from app.storage import ReportStore  # noqa: E402


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _event_payload(event_id: str = "event-ledger") -> dict:
    return {
        "event_id": event_id,
        "edge_id": "edge-a",
        "flow_id": f"flow-{event_id}",
        "session_id": f"session-{event_id}",
        "reported_at": _iso(),
        "event": {
            "identity": {"host_id": "host-l", "event_id": event_id},
            "flow_summary": {"protocol": "TCP", "dst_port": 443, "dst_ip": "1.2.3.4"},
            "edge_assessment": {"edge_label": "C2 Beacon", "edge_confidence": 0.8},
            "lightweight_evidence": {"iocs": []},
            "retrieval_handle": {"evidence_id": f"evidence-{event_id}"},
        },
    }


@pytest.fixture
def store(tmp_path: Path) -> Iterator[ReportStore]:
    previous = os.environ.get("CENTRAL_AGENT_DB_PATH")
    previous_shadow = os.environ.get("CENTRAL_AGENTIC_SHADOW_ENABLED")
    os.environ["CENTRAL_AGENT_DB_PATH"] = str(tmp_path / "central.db")
    os.environ.pop("CENTRAL_AGENTIC_SHADOW_ENABLED", None)
    report_store = ReportStore(str(tmp_path / "central.db"))
    report_store.initialize()
    yield report_store
    os.environ.pop("CENTRAL_AGENTIC_SHADOW_ENABLED", None)
    if previous is None:
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
    else:
        os.environ["CENTRAL_AGENT_DB_PATH"] = previous
    if previous_shadow is None:
        os.environ.pop("CENTRAL_AGENTIC_SHADOW_ENABLED", None)
    else:
        os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = previous_shadow


def test_record_is_noop_when_disabled(store: ReportStore) -> None:
    stored = store.insert_event(_event_payload())
    path = record_shadow_eval(
        store,
        stored["case_id"],
        {"shadow": True, "frame_hash": "abc", "mechanics": {"passed": True}},
    )
    assert path is None
    assert list_shadow_evals(store, stored["case_id"]) == []
    ledger = ledger_path_for_store(store)
    assert ledger is not None
    assert not ledger.exists()


def test_record_and_list_same_case(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    before = store.list_case_timeline(stored["case_id"], limit=50)
    report = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[{"step": 1, "thought": "done"}],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert report is not None
    path = record_shadow_eval(store, stored["case_id"], report)
    after = store.list_case_timeline(stored["case_id"], limit=50)
    assert path is not None
    assert path.exists()
    records = list_shadow_evals(store, stored["case_id"])
    assert len(records) == 1
    assert records[0]["frame_hash"] == report["frame_hash"]
    assert records[0]["shadow"] is True
    assert [entry.get("created_at") for entry in after] == [
        entry.get("created_at") for entry in before
    ]


def test_compare_same_store_same_hash(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    first = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    second = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert first is not None and second is not None
    record_shadow_eval(store, stored["case_id"], first)
    record_shadow_eval(store, stored["case_id"], second)
    records = list_shadow_evals(store, stored["case_id"])
    compared = compare_shadow_evals(records[0], records[1])
    assert compared["same_case"] is True
    assert compared["same_frame_hash"] is True


def test_compare_hash_changes_after_timeline_append(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    first = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    store.append_timeline_entry(stored["case_id"], "observation_note", {"note": "extra"})
    second = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert first is not None and second is not None
    record_shadow_eval(store, stored["case_id"], first)
    record_shadow_eval(store, stored["case_id"], second)
    records = list_shadow_evals(store, stored["case_id"])
    compared = compare_shadow_evals(records[0], records[1])
    assert compared["same_case"] is True
    assert compared["same_frame_hash"] is False


def test_runner_persists_ledger_when_enabled(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    llm = MagicMock()
    llm.chat = AsyncMock(
        return_value=ChatResult(
            content="done",
            tool_calls=None,
            model="m",
            provider_response_id="r",
            raw_message={},
        )
    )
    registry = MagicMock()
    registry.schemas_for = MagicMock(return_value=[])
    runner = CentralAgentRunner(
        llm_client=llm,
        tool_registry=registry,
        intent_router=None,
        store=store,
    )
    result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id=stored["case_id"]))
    records = list_shadow_evals(store, stored["case_id"])
    assert result.shadow_eval is not None
    assert len(records) == 1
    assert records[0]["frame_hash"] == result.shadow_eval["frame_hash"]


def test_summarize_incomplete_with_fewer_than_two_records(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    report = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert report is not None
    record_shadow_eval(store, stored["case_id"], report)
    summary = summarize_shadow_evals(store, stored["case_id"])
    assert summary["complete"] is False
    assert summary["record_count"] == 1
    assert summary["comparison"] is None


def test_summarize_first_vs_last_when_store_unchanged(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    first = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    second = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert first is not None and second is not None
    record_shadow_eval(store, stored["case_id"], first)
    record_shadow_eval(store, stored["case_id"], second)
    summary = summarize_shadow_evals(store, stored["case_id"])
    assert summary["complete"] is True
    assert summary["record_count"] == 2
    assert summary["comparison"]["same_case"] is True
    assert summary["comparison"]["same_frame_hash"] is True


def test_summarize_detects_hash_change(store: ReportStore) -> None:
    os.environ["CENTRAL_AGENTIC_SHADOW_ENABLED"] = "true"
    stored = store.insert_event(_event_payload())
    first = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    store.append_timeline_entry(stored["case_id"], "observation_note", {"note": "later"})
    second = shadow_eval_run(
        store,
        stored["case_id"],
        intent="adjudicate",
        trace=[],
        terminal_category="completed",
        allowed_tools=["get_correlation"],
    )
    assert first is not None and second is not None
    record_shadow_eval(store, stored["case_id"], first)
    record_shadow_eval(store, stored["case_id"], second)
    summary = summarize_shadow_evals(store, stored["case_id"])
    assert summary["complete"] is True
    assert summary["comparison"]["same_frame_hash"] is False
