import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.evidence_cache import EvidenceCache


def test_cache_put_and_fetch_summary_plus():
    cache = EvidenceCache(default_ttl_seconds=60)
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={"headline": "beaconing"},
        evidence={"tokens": ["dns", "txt"]},
        correlated_flows=[{"flow_id": "flow-002"}],
        raw_window={"window_seconds": 5, "snippet": "GET /health"},
    )

    payload = cache.get("event-001", "evidence-001", level="summary_plus")
    assert payload["summary"]["headline"] == "beaconing"
    assert "raw_window" not in payload


def test_cache_get_includes_correlated_flows_level():
    cache = EvidenceCache(default_ttl_seconds=60)
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={"headline": "beaconing"},
        evidence={"tokens": ["dns"]},
        correlated_flows=[{"flow_id": "flow-002"}],
        raw_window={"window_seconds": 5, "snippet": "GET /health"},
    )

    payload = cache.get("event-001", "evidence-001", level="correlated_flows")
    assert payload["evidence"]["tokens"] == ["dns"]
    assert payload["correlated_flows"][0]["flow_id"] == "flow-002"
    assert "raw_window" not in payload


def test_cache_entry_expires_after_ttl():
    now = {"value": 1000.0}
    cache = EvidenceCache(default_ttl_seconds=30, time_source=lambda: now["value"])
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={},
        evidence={},
        correlated_flows=[],
        raw_window=None,
    )

    now["value"] += 31
    with pytest.raises(KeyError):
        cache.get("event-001", "evidence-001", level="summary_plus")


def test_cache_rejects_unknown_level():
    cache = EvidenceCache(default_ttl_seconds=60)
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={},
        evidence={},
        correlated_flows=[],
        raw_window=None,
    )

    with pytest.raises(ValueError):
        cache.get("event-001", "evidence-001", level="unknown")


def test_cache_put_sweeps_other_expired_entries():
    now = {"value": 1000.0}
    cache = EvidenceCache(default_ttl_seconds=10, time_source=lambda: now["value"])
    cache.put(
        event_id="event-001",
        evidence_id="evidence-001",
        summary={},
        evidence={},
        correlated_flows=[],
        raw_window=None,
    )

    now["value"] += 11
    cache.put(
        event_id="event-002",
        evidence_id="evidence-002",
        summary={},
        evidence={},
        correlated_flows=[],
        raw_window=None,
    )

    assert ("event-001", "evidence-001") not in cache._items
    assert ("event-002", "evidence-002") in cache._items
