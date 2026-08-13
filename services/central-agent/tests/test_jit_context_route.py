from __future__ import annotations

import asyncio
import importlib
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import HTTPException

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


def _event_payload(event_id: str = "event-jit-route") -> dict:
    return {
        "edge_id": "edge-a",
        "event_id": event_id,
        "flow_id": f"flow-{event_id}",
        "session_id": f"session-{event_id}",
        "source": "edge-agent",
        "event": {
            "identity": {
                "event_id": event_id,
                "edge_id": "edge-a",
                "flow_id": f"flow-{event_id}",
                "session_id": f"session-{event_id}",
            },
            "edge_assessment": {"edge_label": "Botnet", "edge_confidence": 0.88},
            "lightweight_evidence": {"key_tokens": ["dns"]},
            "retrieval_handle": {
                "evidence_id": f"evidence-{event_id}",
                "available_levels": ["summary_plus"],
            },
        },
    }


@pytest.fixture
def main_mod(tmp_path: Path) -> Iterator[object]:
    previous_db = os.environ.get("CENTRAL_AGENT_DB_PATH")
    previous_shadow = os.environ.get("CENTRAL_CONTEXT_SHADOW_ENABLED")
    os.environ["CENTRAL_AGENT_DB_PATH"] = str(tmp_path / "central.db")
    os.environ.pop("CENTRAL_CONTEXT_SHADOW_ENABLED", None)
    sys.modules.pop("app.main", None)
    main = importlib.import_module("app.main")
    main.store = main.ReportStore(str(tmp_path / "central.db"))
    asyncio.run(main.startup_event())
    yield main
    sys.modules.pop("app.main", None)
    os.environ.pop("CENTRAL_CONTEXT_SHADOW_ENABLED", None)
    if previous_db is None:
        os.environ.pop("CENTRAL_AGENT_DB_PATH", None)
    else:
        os.environ["CENTRAL_AGENT_DB_PATH"] = previous_db
    if previous_shadow is None:
        os.environ.pop("CENTRAL_CONTEXT_SHADOW_ENABLED", None)
    else:
        os.environ["CENTRAL_CONTEXT_SHADOW_ENABLED"] = previous_shadow


def test_jit_context_route_disabled_by_default(main_mod) -> None:
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main_mod.get_jit_context("case-missing", timeline_limit=None))
    assert exc.value.status_code == 404
    detail = exc.value.detail
    assert isinstance(detail, dict)
    assert detail["error_code"] == "CONTEXT_SHADOW_DISABLED"


def test_jit_context_route_unknown_case_when_enabled(main_mod) -> None:
    os.environ["CENTRAL_CONTEXT_SHADOW_ENABLED"] = "true"
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main_mod.get_jit_context("case-missing", timeline_limit=None))
    assert exc.value.status_code == 404
    detail = exc.value.detail
    assert isinstance(detail, dict)
    assert detail["error_code"] == "CASE_NOT_FOUND"


def test_jit_context_route_returns_sealed_shadow_frame(main_mod) -> None:
    os.environ["CENTRAL_CONTEXT_SHADOW_ENABLED"] = "true"
    created = asyncio.run(main_mod.create_event(main_mod.EventPackageIn(**_event_payload())))
    frame = asyncio.run(main_mod.get_jit_context(created.case_id, timeline_limit=5))
    assert frame["shadow"] is True
    assert frame["read_only"] is True
    assert frame["compiler_version"] == "context-compiler/jit-v1"
    assert frame["compiler_hash"]
    assert frame["case_id"] == created.case_id
    assert frame["budget"]["expand_axis"] == "timeline"
    assert frame["budget"]["requested_timeline_limit"] == 5


def test_jit_context_route_does_not_write_store(main_mod) -> None:
    os.environ["CENTRAL_CONTEXT_SHADOW_ENABLED"] = "true"
    created = asyncio.run(main_mod.create_event(main_mod.EventPackageIn(**_event_payload())))
    before = main_mod.store.list_case_timeline(created.case_id, limit=50)
    asyncio.run(main_mod.get_jit_context(created.case_id, timeline_limit=8))
    after = main_mod.store.list_case_timeline(created.case_id, limit=50)
    assert [entry.get("created_at") for entry in after] == [
        entry.get("created_at") for entry in before
    ]
