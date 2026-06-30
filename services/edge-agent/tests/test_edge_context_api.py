"""Tests for Edge context API endpoints introduced in P2.

Covers:
* ``GET /api/v1/events/{event_id}/context`` with level filtering.
* ``GET /api/v1/context/{evidence_id}`` with evidence-id-based lookup.
* HTTP 400 for invalid context level.
* HTTP 404 for missing evidence.
* HTTP 400 for unsupported action type in ``POST /api/v1/actions``.
* ``POST /api/v1/actions`` accepted response shape.
"""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

if "loguru" not in sys.modules:
    class _DummyLogger:
        def remove(self):
            return None

        def add(self, *args, **kwargs):
            return None

        def bind(self, **kwargs):
            return self

        def info(self, *args, **kwargs):
            return None

        def error(self, *args, **kwargs):
            return None

        def exception(self, *args, **kwargs):
            return None

        def warning(self, *args, **kwargs):
            return None

    sys.modules["loguru"] = types.SimpleNamespace(logger=_DummyLogger())


@pytest.fixture
def client():
    sys.modules.pop("app.main", None)
    import app.main

    app.main.central_reporter = MagicMock()
    app.main.evidence_cache.clear()
    app.main.observation_policy.clear()
    return TestClient(app.main.app)


def _populate_evidence():
    import app.main

    app.main.evidence_cache.put(
        event_id="event-ctx-001",
        evidence_id="evidence-ctx-001",
        summary={"label": "C2", "confidence": 0.88},
        evidence={"flows": [{"src_ip": "10.0.0.5"}]},
        correlated_flows=[{"correlated": True}],
    )


class TestEventContextApi:
    def test_returns_summary_level_by_default(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/events/event-ctx-001/context",
            params={
                "evidence_id": "evidence-ctx-001",
                "level": "summary_plus",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["event_id"] == "event-ctx-001"
        assert body["evidence_id"] == "evidence-ctx-001"
        assert body["level"] == "summary_plus"
        assert "summary" in body["payload"]
        assert "evidence" not in body["payload"]

    def test_evidence_plus_level_includes_evidence(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/events/event-ctx-001/context",
            params={
                "evidence_id": "evidence-ctx-001",
                "level": "evidence_plus",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["level"] == "evidence_plus"
        assert "evidence" in body["payload"]
        assert "correlated_flows" not in body["payload"]

    def test_correlated_flows_level_includes_correlated_flows(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/events/event-ctx-001/context",
            params={
                "evidence_id": "evidence-ctx-001",
                "level": "correlated_flows",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["level"] == "correlated_flows"
        assert "correlated_flows" in body["payload"]
        assert "raw_window" not in body["payload"]

    def test_raw_window_level_is_rejected(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/events/event-ctx-001/context",
            params={
                "evidence_id": "evidence-ctx-001",
                "level": "raw_window",
            },
        )

        assert response.status_code == 400
        detail = response.json()
        assert detail["error_code"] == "INVALID_CONTEXT_LEVEL"

    def test_rejects_invalid_context_level(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/events/event-ctx-001/context",
            params={
                "evidence_id": "evidence-ctx-001",
                "level": "full_dump",
            },
        )

        assert response.status_code == 400
        detail = response.json()
        assert detail["error_code"] == "INVALID_CONTEXT_LEVEL"

    def test_returns_404_for_missing_evidence(self, client):
        response = client.get(
            "/api/v1/events/nonexistent-event/context",
            params={
                "evidence_id": "nonexistent-evidence",
                "level": "summary_plus",
            },
        )

        assert response.status_code == 404
        detail = response.json()
        assert detail["error_code"] == "EVIDENCE_NOT_FOUND"

    def test_evidence_id_route_returns_same_context(self, client):
        _populate_evidence()

        response = client.get(
            "/api/v1/context/evidence-ctx-001",
            params={
                "event_id": "event-ctx-001",
                "level": "evidence_plus",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["evidence_id"] == "evidence-ctx-001"
        assert body["event_id"] == "event-ctx-001"
        assert "evidence" in body["payload"]


class TestEdgeActionsApi:
    def test_dispatches_supported_action_and_returns_accepted(self, client):
        response = client.post(
            "/api/v1/actions",
            json={
                "action_type": "track_entity",
                "case_id": "case-001",
                "event_id": "event-001",
                "entity": "10.0.0.5",
                "tracking_ttl_seconds": 60,
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"
        assert body["action_type"] == "track_entity"
        assert body["case_id"] == "case-001"

    def test_rejects_unsupported_action_type(self, client):
        response = client.post(
            "/api/v1/actions",
            json={
                "action_type": "block_ip",
                "case_id": "case-001",
                "event_id": "event-001",
            },
        )

        assert response.status_code == 400
        detail = response.json()
        assert detail["error_code"] == "UNSUPPORTED_ACTION"

    def test_increase_observation_action_is_accepted(self, client):
        response = client.post(
            "/api/v1/actions",
            json={
                "action_type": "increase_observation",
                "case_id": "case-002",
                "event_id": "event-002",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"
        assert body["action_type"] == "increase_observation"

    def test_raise_priority_action_is_accepted(self, client):
        response = client.post(
            "/api/v1/actions",
            json={
                "action_type": "raise_priority",
                "case_id": "case-003",
                "event_id": "event-003",
                "entity": {"ip": "10.0.0.9"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"

    def test_extend_window_action_is_accepted(self, client):
        response = client.post(
            "/api/v1/actions",
            json={
                "action_type": "extend_window",
                "case_id": "case-004",
                "event_id": "event-004",
                "tracking_ttl_seconds": 120,
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "accepted"
        assert body["action_type"] == "extend_window"
