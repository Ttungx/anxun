"""Tests for Central-to-Edge action dispatch and context retrieval loop (P2).

Covers:
* ``EdgeClient.request_context`` validation and error paths.
* ``EdgeClient.dispatch_action`` validation and error paths.
* ``EdgeClient._validate_edge_id`` safe-identifier enforcement.
* ``EdgeClient._normalize_base_url`` edge URL map parsing.
* Runner-backed review action dispatch records timeline and storage entries.
* Runner-backed review context request flow when evidence is thin.
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


# ── EdgeClient unit tests ──────────────────────────────────────────────


class TestEdgeClientValidation:
    def test_validate_edge_id_rejects_empty(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(edge_url_map={})

        with pytest.raises(HTTPException) as exc_info:
            client._validate_edge_id("")
        assert exc_info.value.status_code == 400
        assert "EDGE_CONTEXT_UNSAFE_EDGE_ID" in str(exc_info.value.detail)

    def test_validate_edge_id_rejects_special_chars(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(edge_url_map={})

        with pytest.raises(HTTPException) as exc_info:
            client._validate_edge_id("edge/../etc")
        assert exc_info.value.status_code == 400

    def test_validate_edge_id_accepts_safe_identifier(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(edge_url_map={"edge-a": "http://10.0.0.1:8000"})
        result = client._validate_edge_id("edge-a")
        assert result == "edge-a"

    def test_validate_token_rejects_empty(self):
        from app.edge_client import EdgeClient

        client = EdgeClient()

        with pytest.raises(HTTPException) as exc_info:
            client._validate_token("", field_name="event_id")
        assert exc_info.value.status_code == 400

    def test_validate_token_rejects_url_chars(self):
        from app.edge_client import EdgeClient

        client = EdgeClient()

        with pytest.raises(HTTPException) as exc_info:
            client._validate_token("a/b?c#d", field_name="event_id")
        assert exc_info.value.status_code == 400

    def test_validate_token_accepts_clean_value(self):
        from app.edge_client import EdgeClient

        client = EdgeClient()
        result = client._validate_token("clean-value-001", field_name="event_id")
        assert result == "clean-value-001"

    def test_require_base_url_raises_for_unmapped_edge(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(edge_url_map={})

        with pytest.raises(HTTPException) as exc_info:
            client._require_base_url("unmapped-edge")
        assert exc_info.value.status_code == 400
        assert "EDGE_CONTEXT_UNMAPPED_EDGE" in str(exc_info.value.detail)


class TestEdgeClientEdgeUrlMap:
    def test_loads_edge_url_map_from_env(self, monkeypatch):
        monkeypatch.setenv(
            "EDGE_CONTEXT_URL_MAP",
            '{"edge-a": "http://10.0.0.1:8000", "edge-b": "https://10.0.0.2:8000"}',
        )

        from app.edge_client import EdgeClient

        client = EdgeClient()
        assert client.edge_url_map == {
            "edge-a": "http://10.0.0.1:8000",
            "edge-b": "https://10.0.0.2:8000",
        }

    def test_ignores_invalid_json_env(self, monkeypatch):
        monkeypatch.setenv("EDGE_CONTEXT_URL_MAP", "not-json")

        from app.edge_client import EdgeClient

        client = EdgeClient()
        assert client.edge_url_map == {}

    def test_constructor_map_overrides_env(self, monkeypatch):
        monkeypatch.setenv("EDGE_CONTEXT_URL_MAP", '{"env-edge": "http://10.0.0.3:8000"}')

        from app.edge_client import EdgeClient

        client = EdgeClient(
            edge_url_map={"explicit-edge": "http://10.0.0.4:8000"}
        )
        assert "explicit-edge" in client.edge_url_map
        assert client.edge_url_map["explicit-edge"] == "http://10.0.0.4:8000"

    def test_rejects_url_with_credentials(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(timeout_seconds=5)

        result = client._normalize_base_url("http://user:pass@10.0.0.1:8000")
        assert result is None

    def test_rejects_url_with_query_string(self):
        from app.edge_client import EdgeClient

        client = EdgeClient(timeout_seconds=5)

        result = client._normalize_base_url("http://10.0.0.1:8000?x=1")
        assert result is None


# ── Runner-backed review action dispatch tests ─────────────────────────


def _store_for_case(case_id="case-loop-001", edge_id="edge-a"):
    store = MagicMock()
    store.get_case.return_value = {
        "case_id": case_id,
        "primary_event_id": "event-loop-001",
        "status": "new",
        "priority": "medium",
        "edge_ids": [edge_id],
        "opened_at": "2026-05-05T10:00:00Z",
        "updated_at": "2026-05-05T10:00:00Z",
        "final_label": None,
        "final_confidence": None,
        "resolution_reason": None,
    }
    store.list_case_events.return_value = [
        {
            "event_id": "event-loop-001",
            "case_id": case_id,
            "edge_id": edge_id,
            "flow_id": "flow-loop-001",
            "session_id": "session-loop-001",
            "source": "edge-agent",
            "reported_at": "2026-05-05T10:00:00Z",
            "received_at": "2026-05-05T10:00:00Z",
            "event": {
                "identity": {
                    "event_id": "event-loop-001",
                    "edge_id": edge_id,
                    "flow_id": "flow-loop-001",
                },
                "edge_assessment": {
                    "edge_label": "C2",
                    "edge_confidence": 0.95,
                },
                "lightweight_evidence": {"iocs": ["10.0.0.5", "evil.com"], "key_tokens": ["beacon"]},
                "retrieval_handle": {
                    "evidence_id": "evidence-loop-001",
                    "available_levels": ["summary_plus", "evidence_plus"],
                    "supports_followup_tracking": True,
                },
                "flow_summary": {"dst_ip": "10.0.0.5"},
            },
        }
    ]
    store.build_correlation_summary.return_value = {
        "case_id": case_id,
        "event_count": 1,
        "edge_count": 1,
        "edge_ids": [edge_id],
        "label_counts": {"C2": 1},
        "cross_edge_signal_count": 0,
        "cross_edge_signals": [],
        "time_window": {
            "first_reported_at": "2026-05-05T10:00:00Z",
            "last_reported_at": "2026-05-05T10:00:00Z",
            "window_seconds": 0,
        },
    }
    store.append_timeline_entry = MagicMock()
    store.resolve_case = MagicMock()
    store.insert_correction = MagicMock()
    store.record_action_dispatch = MagicMock()
    store.has_pending_context_request = MagicMock(return_value=False)
    return store


class TestReviewActionDispatch(unittest.IsolatedAsyncioTestCase):
    def _agent_result(self, *, final_label: str, confidence: float, reason: str):
        from app.agent.result import AgentResult

        return AgentResult(
            intent="adjudicate",
            decision=None,
            final_label=None,
            confidence=None,
            reason=reason,
            reasoning_trace=[
                {
                    "tool": "resolve_case",
                    "arguments": {
                        "final_label": final_label,
                        "confidence": confidence,
                        "reason": reason,
                    },
                    "finding": {},
                }
            ],
            model="mock-model",
        )

    async def _run_review(self, *, store, edge_client, runner):
        import app.main as main

        original_store, original_edge_client, original_get_runner = (
            main.store,
            main.edge_client,
            main.get_runner,
        )
        main.store = store
        main.edge_client = edge_client
        main.get_runner = lambda: runner
        try:
            return await main.review_case_with_runner("case-loop-001")
        finally:
            main.store = original_store
            main.edge_client = original_edge_client
            main.get_runner = original_get_runner

    async def test_high_confidence_review_dispatches_track_entity_action(self):
        from app.edge_client import EdgeClient

        store = _store_for_case()
        edge_client = MagicMock(spec=EdgeClient)
        edge_client.request_context = AsyncMock(return_value={"status": "ok"})
        edge_client.dispatch_action = AsyncMock(
            return_value={"status": "accepted", "action_type": "track_entity"}
        )
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value=self._agent_result(
                final_label="C2",
                confidence=0.95,
                reason="high confidence beaconing",
            )
        )

        result = await self._run_review(store=store, edge_client=edge_client, runner=runner)

        assert result["decision"] == "confirm"
        assert result["final_label"] == "C2"

        edge_client.dispatch_action.assert_called()
        call_kwargs = edge_client.dispatch_action.call_args.kwargs
        assert call_kwargs["action_type"] == "track_entity"
        assert call_kwargs["edge_id"] == "edge-a"

        store.append_timeline_entry.assert_called()
        store.resolve_case.assert_called_once()
        store.record_action_dispatch.assert_called()

    async def test_low_confidence_edge_label_requests_more_context(self):
        from app.edge_client import EdgeClient

        store = _store_for_case()
        store.list_case_events.return_value[0]["event"]["edge_assessment"]["edge_label"] = "Unknown"
        store.list_case_events.return_value[0]["event"]["edge_assessment"]["edge_confidence"] = 0.3

        edge_client = MagicMock(spec=EdgeClient)
        edge_client.request_context = AsyncMock(return_value={"extra": "context"})
        edge_client.dispatch_action = AsyncMock(
            return_value={"status": "accepted", "action_type": "increase_observation"}
        )
        runner = MagicMock()
        runner.run = AsyncMock()

        result = await self._run_review(store=store, edge_client=edge_client, runner=runner)

        assert result["decision"] == "request_more_context"
        edge_client.request_context.assert_called_once()
        edge_client.dispatch_action.assert_called_once()
        runner.run.assert_not_called()

        timeline_calls = [
            call.args[1]
            for call in store.append_timeline_entry.call_args_list
        ]
        assert "context_requested" in timeline_calls
        assert "edge_action_dispatched" in timeline_calls

    async def test_pending_context_request_skips_duplicate_request(self):
        from app.edge_client import EdgeClient

        store = _store_for_case()
        store.has_pending_context_request.return_value = True
        store.list_case_events.return_value[0]["event"]["edge_assessment"]["edge_label"] = "Unknown"

        edge_client = MagicMock(spec=EdgeClient)
        edge_client.request_context = AsyncMock(return_value={"status": "ok"})
        edge_client.dispatch_action = AsyncMock(return_value={"status": "accepted"})
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value=self._agent_result(
                final_label="Unknown",
                confidence=0.5,
                reason="unable to determine",
            )
        )

        await self._run_review(store=store, edge_client=edge_client, runner=runner)

        edge_client.request_context.assert_not_called()
        store.resolve_case.assert_called_once()

    async def test_runner_runtime_name_propagated_to_timeline_and_storage(self):
        from app.edge_client import EdgeClient

        store = _store_for_case()
        edge_client = MagicMock(spec=EdgeClient)
        edge_client.request_context = AsyncMock(return_value={"status": "ok"})
        edge_client.dispatch_action = AsyncMock(return_value={"status": "accepted"})
        runner = MagicMock()
        runner.run = AsyncMock(
            return_value=self._agent_result(
                final_label="C2",
                confidence=0.94,
                reason="confirmed",
            )
        )

        await self._run_review(store=store, edge_client=edge_client, runner=runner)

        for call in store.append_timeline_entry.call_args_list:
            kwargs = call.kwargs
            if "runtime" in kwargs:
                assert kwargs["runtime"] == "runner"

        store.record_action_dispatch.assert_called()
        record_kwargs = store.record_action_dispatch.call_args.kwargs
        assert record_kwargs.get("runtime") == "runner"


# ── EdgeClient resilience (retry / tiered timeouts / connection reuse) ───


class TestEdgeClientResilience:
    """Retry on transient errors (ConnectError/ReadTimeout/5xx), no retry on
    4xx, tiered timeouts via env, and a shared connection-pooled client."""

    def _client(self, **env):
        import httpx
        from app.edge_client import EdgeClient

        for key, value in env.items():
            os.environ[key] = value
        try:
            client = EdgeClient(edge_url_map={"edge-a": "http://10.0.0.1:8000"})
        finally:
            for key in env:
                os.environ.pop(key, None)
        return client

    def test_request_context_retries_on_connect_error_then_succeeds(self):
        import asyncio
        import httpx
        from app.edge_client import EdgeClient

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] < 3:
                raise httpx.ConnectError("boom", request=request)
            return httpx.Response(200, json={"level": "summary_plus", "ok": True})

        transport = httpx.MockTransport(handler)
        client = EdgeClient(
            edge_url_map={"edge-a": "http://10.0.0.1:8000"},
            max_retries=3,
            backoff_seconds=0,  # no real sleeping in tests
            transport=transport,
        )
        result = asyncio.run(client.request_context(
            edge_id="edge-a", event_id="ev-1", evidence_id="evi-1", level="summary_plus",
        ))
        assert result["ok"] is True
        assert calls["n"] == 3

    def test_request_context_does_not_retry_on_4xx(self):
        import asyncio
        import httpx
        from app.edge_client import EdgeClient

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(404, text="not found")

        transport = httpx.MockTransport(handler)
        client = EdgeClient(
            edge_url_map={"edge-a": "http://10.0.0.1:8000"},
            max_retries=3, backoff_seconds=0, transport=transport,
        )
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(client.request_context(
                edge_id="edge-a", event_id="ev-1", evidence_id="evi-1", level="summary_plus",
            ))
        assert exc_info.value.status_code == 503
        assert calls["n"] == 1  # 4xx not retried

    def test_request_context_retries_on_5xx_then_raises_after_max(self):
        import asyncio
        import httpx
        from app.edge_client import EdgeClient

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(503, text="edge down")

        transport = httpx.MockTransport(handler)
        client = EdgeClient(
            edge_url_map={"edge-a": "http://10.0.0.1:8000"},
            max_retries=2, backoff_seconds=0, transport=transport,
        )
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(client.request_context(
                edge_id="edge-a", event_id="ev-1", evidence_id="evi-1", level="summary_plus",
            ))
        assert exc_info.value.status_code == 503
        # initial attempt + 2 retries = 3 total
        assert calls["n"] == 3

    def test_dispatch_action_retries_on_read_timeout_then_succeeds(self):
        import asyncio
        import httpx
        from app.edge_client import EdgeClient

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] < 2:
                raise httpx.ReadTimeout("slow", request=request)
            return httpx.Response(200, json={"status": "accepted", "action_type": "increase_observation"})

        transport = httpx.MockTransport(handler)
        client = EdgeClient(
            edge_url_map={"edge-a": "http://10.0.0.1:8000"},
            max_retries=2, backoff_seconds=0, transport=transport,
        )
        result = asyncio.run(client.dispatch_action(
            edge_id="edge-a", action_type="increase_observation",
            case_id="c1", event_id="ev-1", payload={},
        ))
        assert result["status"] == "accepted"
        assert calls["n"] == 2

    def test_tiered_timeouts_from_env(self, monkeypatch):
        from app.edge_client import EdgeClient

        monkeypatch.setenv("EDGE_CONTEXT_TIMEOUT_SECONDS", "7")
        monkeypatch.setenv("EDGE_ACTION_TIMEOUT_SECONDS", "12")
        monkeypatch.setenv("EDGE_MAX_RETRIES", "4")
        client = EdgeClient(edge_url_map={"edge-a": "http://10.0.0.1:8000"})
        assert client.context_timeout == 7.0
        assert client.action_timeout == 12.0
        assert client.max_retries == 4

    def test_validation_still_enforced_before_any_http(self):
        # SSRF/regex/token validation must run regardless of resilience layer.
        import asyncio
        from app.edge_client import EdgeClient

        client = EdgeClient(edge_url_map={"edge-a": "http://10.0.0.1:8000"}, max_retries=3)
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(client.request_context(
                edge_id="edge-a", event_id="bad/value", evidence_id="evi-1", level="summary_plus",
            ))
        assert exc_info.value.status_code == 400
        assert "EDGE_CONTEXT_INVALID_ARGUMENT" in str(exc_info.value.detail)
