import unittest
from unittest.mock import AsyncMock
from pydantic import BaseModel

from app.agent.tool_registry import ToolRegistry
from app.agent.tools.base import BaseTool, ToolError
from app.agent.tools.read_flow_intel import GetFlowIntel
from app.agent.tools.read_correlation import GetCorrelation
from app.agent.tools.fetch_edge_context import FetchEdgeContext
from app.agent.tools.get_edge_posture import GetEdgePosture
from app.agent.tools.search_threat_history import SearchThreatHistory
from app.agent.tools.dispatch_edge_action import DispatchEdgeAction
from app.agent.tools.resolve_case import ResolveCase
from app.agent.tools.record_correction import RecordCorrection


class AddParams(BaseModel):
    a: float
    b: float


class AddTool(BaseTool):
    name = "add"
    description = "Add two numbers"
    params_model = AddParams

    async def execute_validated(self, a: float, b: float) -> dict:
        return {"sum": a + b}


class TestBaseTool(unittest.TestCase):
    def test_execute_validates_params_and_returns_result(self):
        import asyncio
        tool = AddTool(deps=None)
        result = asyncio.run(tool.execute({"a": 1.5, "b": 2}))
        self.assertEqual(result, {"sum": 3.5})

    def test_execute_rejects_bad_params(self):
        import asyncio
        tool = AddTool(deps=None)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({"a": "x", "b": 2}))

    def test_to_openai_schema_has_required_fields(self):
        schema = AddTool(deps=None).to_openai_schema()
        self.assertEqual(schema["type"], "function")
        self.assertEqual(schema["function"]["name"], "add")
        self.assertIn("a", schema["function"]["parameters"]["properties"])


class TestToolRegistry(unittest.TestCase):
    def test_register_and_get_by_name(self):
        registry = ToolRegistry()
        registry.register(AddTool)
        self.assertIsInstance(registry.get("add"), AddTool)

    def test_get_unknown_returns_none(self):
        registry = ToolRegistry()
        self.assertIsNone(registry.get("nonexistent"))

    def test_schemas_for_whitelist(self):
        registry = ToolRegistry()
        registry.register(AddTool)
        schemas = registry.schemas_for(["add"])
        self.assertEqual(len(schemas), 1)
        self.assertEqual(schemas[0]["function"]["name"], "add")

    def test_schemas_for_excludes_non_whitelisted(self):
        registry = ToolRegistry()
        registry.register(AddTool)
        schemas = registry.schemas_for([])
        self.assertEqual(schemas, [])


class FlowIntelFakeStore:
    def __init__(self, event_payload):
        self._events = [{"event_id": "event-001", "edge_id": "edge-a", "event": event_payload}]

    def list_case_events(self, case_id: str):
        return list(self._events)


class TestGetFlowIntel(unittest.TestCase):
    def _make_event(self, **overrides):
        base = {
            "identity": {"flow_id": "flow-001"},
            "flow_summary": {"src_ip": "10.0.0.1", "dst_ip": "8.8.8.8", "dst_port": 58000, "protocol": "TCP"},
            "edge_assessment": {"edge_label": "Tinba", "edge_confidence": 0.88},
            "lightweight_evidence": {"key_tokens": ["dns", "beacon"], "statistical_features": {
                "avg_inter_arrival": 0.2, "high_port_ratio": 1.0, "packet_rate": 50.0, "tcp_ratio": 1.0
            }},
            "retrieval_handle": {"evidence_id": "ev-001", "available_levels": ["summary_plus"]},
        }
        base.update(overrides)
        return base

    def test_returns_edge_label_and_five_tuple(self):
        import asyncio
        store = FlowIntelFakeStore(self._make_event())
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertEqual(result["edge_label"], "Tinba")
        self.assertEqual(result["edge_confidence"], 0.88)
        self.assertEqual(result["five_tuple"]["dst_port"], 58000)

    def test_feature_interpretation_uses_statistical_features_and_flags_behavior(self):
        import asyncio
        store = FlowIntelFakeStore(self._make_event())
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        interp = result["feature_interpretation"]
        self.assertIsInstance(interp, list)
        self.assertTrue(any("beacon" in s.lower() or "c2" in s.lower() for s in interp))
        self.assertTrue(any("packet rate" in s.lower() and "tcp" in s.lower() for s in interp))

    def test_feature_interpretation_falls_back_to_features(self):
        import asyncio
        event = self._make_event(lightweight_evidence={"key_tokens": ["dns"], "features": {
            "avg_inter_arrival": 0.2, "high_port_ratio": 1.0, "packet_rate": 5.0, "tcp_ratio": 0.1
        }})
        store = FlowIntelFakeStore(event)
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertTrue(any("beacon" in s.lower() or "c2" in s.lower() for s in result["feature_interpretation"]))

    def test_feature_interpretation_empty_when_no_features(self):
        import asyncio
        store = FlowIntelFakeStore(self._make_event(lightweight_evidence={"key_tokens": []}))
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertEqual(result["feature_interpretation"], [])

    def test_returns_evidence_levels_available(self):
        import asyncio
        store = FlowIntelFakeStore(self._make_event())
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertEqual(result["evidence_levels_available"], ["summary_plus"])

    def test_raises_on_missing_event(self):
        import asyncio
        from app.agent.tools.base import ToolError
        store = FlowIntelFakeStore(self._make_event())
        tool = GetFlowIntel(deps=store)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({"case_id": "case-001", "event_id": "nope"}))

    def test_rejects_empty_case_id_and_event_id(self):
        import asyncio
        store = FlowIntelFakeStore(self._make_event())
        tool = GetFlowIntel(deps=store)
        for args in (
            {"case_id": "", "event_id": "event-001"},
            {"case_id": "   ", "event_id": "event-001"},
            {"case_id": "case-001", "event_id": ""},
            {"case_id": "case-001", "event_id": "   "},
        ):
            with self.subTest(args=args):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute(args))

    def test_malformed_nested_blocks_are_treated_as_empty(self):
        import asyncio
        store = FlowIntelFakeStore({
            "edge_assessment": "not-a-dict",
            "flow_summary": "not-a-dict",
            "lightweight_evidence": "not-a-dict",
            "retrieval_handle": "not-a-dict",
        })
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertEqual(result["edge_label"], "Unknown")
        self.assertEqual(result["five_tuple"]["dst_port"], None)
        self.assertEqual(result["feature_interpretation"], [])
        self.assertEqual(result["token_excerpt"], [])
        self.assertEqual(result["evidence_levels_available"], [])

    def test_malformed_event_payload_is_treated_as_empty(self):
        import asyncio
        store = FlowIntelFakeStore("not-a-dict")
        tool = GetFlowIntel(deps=store)
        result = asyncio.run(tool.execute({"case_id": "case-001", "event_id": "event-001"}))
        self.assertEqual(result["edge_label"], "Unknown")
        self.assertEqual(result["five_tuple"], {
            "src_ip": None,
            "dst_ip": None,
            "src_port": None,
            "dst_port": None,
            "protocol": None,
        })
        self.assertEqual(result["feature_interpretation"], [])


class CorrelationFakeStore:
    def build_correlation_summary(self, case_id: str):
        return {"case_id": case_id, "edge_ids": ["edge-a", "edge-b"], "cross_edge_signal_count": 2}


class TestGetCorrelation(unittest.TestCase):
    def test_returns_correlation_summary(self):
        import asyncio
        tool = GetCorrelation(deps=CorrelationFakeStore())
        result = asyncio.run(tool.execute({"case_id": "case-001"}))
        self.assertEqual(result["case_id"], "case-001")
        self.assertEqual(result["edge_ids"], ["edge-a", "edge-b"])

    def test_rejects_empty_case_id(self):
        import asyncio
        tool = GetCorrelation(deps=CorrelationFakeStore())
        for args in ({"case_id": ""}, {"case_id": "   "}):
            with self.subTest(args=args):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute(args))


class TestFetchEdgeContext(unittest.TestCase):
    def test_calls_edge_client_request_context(self):
        import asyncio
        deps = AsyncMock()
        deps.request_context.return_value = {"level": "summary_plus", "data": {"k": "v"}}
        tool = FetchEdgeContext(deps=deps)
        result = asyncio.run(tool.execute({
            "edge_id": "edge1",
            "event_id": "ev-1",
            "evidence_id": "evi-1",
            "level": "summary_plus",
        }))
        deps.request_context.assert_awaited_once_with(
            edge_id="edge1", event_id="ev-1", evidence_id="evi-1", level="summary_plus"
        )
        self.assertEqual(result["level"], "summary_plus")

    def test_rejects_invalid_level_raw_window(self):
        import asyncio
        deps = AsyncMock()
        tool = FetchEdgeContext(deps=deps)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({
                "edge_id": "edge1", "event_id": "ev-1",
                "evidence_id": "evi-1", "level": "raw_window",
            }))
        deps.request_context.assert_not_awaited()

    def test_rejects_other_invalid_level(self):
        import asyncio
        deps = AsyncMock()
        tool = FetchEdgeContext(deps=deps)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({
                "edge_id": "edge1", "event_id": "ev-1",
                "evidence_id": "evi-1", "level": "nonsense",
            }))
        deps.request_context.assert_not_awaited()

    def test_rejects_blank_edge_id(self):
        import asyncio
        deps = AsyncMock()
        tool = FetchEdgeContext(deps=deps)
        for raw in ("", "   "):
            with self.subTest(edge_id=raw):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({
                        "edge_id": raw, "event_id": "ev-1",
                        "evidence_id": "evi-1", "level": "summary_plus",
                    }))
        deps.request_context.assert_not_awaited()

    def test_rejects_blank_other_fields(self):
        import asyncio
        deps = AsyncMock()
        tool = FetchEdgeContext(deps=deps)
        for args in (
            {"edge_id": "edge1", "event_id": "", "evidence_id": "evi-1", "level": "summary_plus"},
            {"edge_id": "edge1", "event_id": "   ", "evidence_id": "evi-1", "level": "summary_plus"},
            {"edge_id": "edge1", "event_id": "ev-1", "evidence_id": "", "level": "summary_plus"},
            {"edge_id": "edge1", "event_id": "ev-1", "evidence_id": "  ", "level": "summary_plus"},
            {"edge_id": "edge1", "event_id": "ev-1", "evidence_id": "evi-1", "level": ""},
            {"edge_id": "edge1", "event_id": "ev-1", "evidence_id": "evi-1", "level": " "},
        ):
            with self.subTest(args=args):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute(args))
        deps.request_context.assert_not_awaited()


class EdgePostureFakeStore:
    def __init__(self, posture):
        self._posture = posture
        self.captured_window_hours = None
        self.call_count = 0

    def get_edge_posture(self, edge_id, window_hours=1):
        self.call_count += 1
        self.captured_window_hours = window_hours
        return self._posture


class TestGetEdgePosture(unittest.TestCase):
    def test_returns_posture(self):
        import asyncio
        posture = {
            "edge_id": "edge1",
            "report_count": 5,
            "label_distribution": {"Tinba": 3},
            "anomaly_rate": 0.6,
        }
        store = EdgePostureFakeStore(posture)
        tool = GetEdgePosture(deps=store)
        result = asyncio.run(tool.execute({"edge_id": "edge1", "window_hours": 2}))
        self.assertEqual(result, posture)
        self.assertEqual(result["report_count"], 5)
        self.assertEqual(result["anomaly_rate"], 0.6)
        self.assertEqual(store.captured_window_hours, 2)

    def test_default_window(self):
        import asyncio
        store = EdgePostureFakeStore({"edge_id": "edge1"})
        tool = GetEdgePosture(deps=store)
        result = asyncio.run(tool.execute({"edge_id": "edge1"}))
        self.assertEqual(result["edge_id"], "edge1")
        self.assertEqual(store.captured_window_hours, 1)

    def test_rejects_blank_edge_id(self):
        import asyncio
        store = EdgePostureFakeStore({"edge_id": "edge1"})
        tool = GetEdgePosture(deps=store)
        for raw in ("", "   "):
            with self.subTest(edge_id=raw):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({"edge_id": raw}))
        self.assertEqual(store.call_count, 0)

    def test_rejects_non_positive_window(self):
        import asyncio
        store = EdgePostureFakeStore({"edge_id": "edge1"})
        tool = GetEdgePosture(deps=store)
        for wh in (0, -1):
            with self.subTest(window_hours=wh):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({"edge_id": "edge1", "window_hours": wh}))
        self.assertEqual(store.call_count, 0)


class HistoryFakeStore:
    def __init__(self):
        self.calls = []

    def search_threat_history(self, **kwargs):
        self.calls.append(kwargs)
        return [{
            "case_id": "case-old",
            "edge_id": "edge3",
            "event_id": "ev-old",
            "matched_signal": "ioc",
            "reported_at": "2026-06-18T00:00:00Z",
        }]


class TestSearchThreatHistory(unittest.TestCase):
    def test_search_by_ioc(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        result = asyncio.run(tool.execute({"query_type": "ioc", "value": "8.8.8.8"}))
        self.assertEqual(len(result["matches"]), 1)
        self.assertEqual(result["matches"][0]["edge_id"], "edge3")
        self.assertEqual(len(store.calls), 1)
        self.assertEqual(store.calls[-1], {
            "query_type": "ioc",
            "value": "8.8.8.8",
            "time_window_hours": None,
            "edge_ids": None,
        })

    def test_returns_query_echo(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        result = asyncio.run(tool.execute({"query_type": "ioc", "value": "8.8.8.8"}))
        self.assertEqual(result["query_type"], "ioc")
        self.assertEqual(result["value"], "8.8.8.8")

    def test_rejects_bad_query_type(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({"query_type": "invalid", "value": "x"}))
        self.assertEqual(len(store.calls), 0)

    def test_rejects_blank_query_type(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        for raw in ("", "   "):
            with self.subTest(query_type=raw):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({"query_type": raw, "value": "x"}))
        self.assertEqual(len(store.calls), 0)

    def test_rejects_blank_value(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        for raw in ("", "   "):
            with self.subTest(value=raw):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({"query_type": "ioc", "value": raw}))
        self.assertEqual(len(store.calls), 0)

    def test_forwards_optional_filters(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        result = asyncio.run(tool.execute({
            "query_type": "label",
            "value": "Tinba",
            "time_window_hours": 24,
            "edge_ids": ["edge3"],
        }))
        self.assertEqual(len(store.calls), 1)
        self.assertEqual(store.calls[-1], {
            "query_type": "label",
            "value": "Tinba",
            "time_window_hours": 24,
            "edge_ids": ["edge3"],
        })
        self.assertEqual(result["matches"], [{
            "case_id": "case-old", "edge_id": "edge3", "event_id": "ev-old",
            "matched_signal": "ioc", "reported_at": "2026-06-18T00:00:00Z",
        }])

    def test_rejects_non_positive_time_window(self):
        import asyncio
        store = HistoryFakeStore()
        tool = SearchThreatHistory(deps=store)
        for wh in (0, -1):
            with self.subTest(time_window_hours=wh):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({
                        "query_type": "ioc", "value": "8.8.8.8", "time_window_hours": wh,
                    }))
        self.assertEqual(len(store.calls), 0)

    def test_to_openai_schema(self):
        schema = SearchThreatHistory(deps=None).to_openai_schema()
        self.assertEqual(schema["type"], "function")
        self.assertEqual(schema["function"]["name"], "search_threat_history")
        self.assertIn("query_type", schema["function"]["parameters"]["properties"])


class TestDispatchEdgeAction(unittest.TestCase):
    def test_dispatch_increase_observation_calls_client(self):
        import asyncio
        deps = AsyncMock()
        deps.dispatch_action.return_value = {"status": "sent"}
        tool = DispatchEdgeAction(deps=deps)
        result = asyncio.run(tool.execute({
            "edge_id": "edge1", "case_id": "case1",
            "action_type": "increase_observation", "event_id": "ev1",
            "payload": {"entity": "8.8.8.8"},
        }))
        deps.dispatch_action.assert_awaited_once_with(
            edge_id="edge1", case_id="case1",
            action_type="increase_observation", event_id="ev1",
            payload={"entity": "8.8.8.8"},
        )
        self.assertEqual(result, {"status": "sent"})

    def test_dispatch_track_entity_calls_client(self):
        import asyncio
        deps = AsyncMock()
        deps.dispatch_action.return_value = {"status": "sent"}
        tool = DispatchEdgeAction(deps=deps)
        asyncio.run(tool.execute({
            "edge_id": "edge1", "case_id": "case1",
            "action_type": "track_entity", "event_id": "ev1", "payload": {},
        }))
        deps.dispatch_action.assert_awaited_once_with(
            edge_id="edge1", case_id="case1",
            action_type="track_entity", event_id="ev1", payload={},
        )

    def test_rejects_invalid_action_type(self):
        import asyncio
        deps = AsyncMock()
        tool = DispatchEdgeAction(deps=deps)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({
                "edge_id": "edge1", "case_id": "case1",
                "action_type": "quarantine", "event_id": "ev1", "payload": {},
            }))
        deps.dispatch_action.assert_not_awaited()

    def test_rejects_blank_identifiers(self):
        import asyncio
        deps = AsyncMock()
        tool = DispatchEdgeAction(deps=deps)
        base = {"edge_id": "edge1", "case_id": "case1",
                "action_type": "track_entity", "event_id": "ev1", "payload": {}}
        for field in ("edge_id", "case_id", "action_type", "event_id"):
            for blank in ("", "   "):
                args = dict(base)
                args[field] = blank
                with self.subTest(field=field, value=blank):
                    with self.assertRaises(ToolError):
                        asyncio.run(tool.execute(args))
        deps.dispatch_action.assert_not_awaited()

    def test_default_payload_is_empty_dict(self):
        import asyncio
        deps = AsyncMock()
        deps.dispatch_action.return_value = {"status": "sent"}
        tool = DispatchEdgeAction(deps=deps)
        asyncio.run(tool.execute({
            "edge_id": "edge1", "case_id": "case1",
            "action_type": "track_entity", "event_id": "ev1",
        }))
        deps.dispatch_action.assert_awaited_once_with(
            edge_id="edge1", case_id="case1",
            action_type="track_entity", event_id="ev1", payload={},
        )


class ResolveFakeStore:
    def __init__(self):
        self.calls = []

    def resolve_case(self, case_id, *, final_label, final_confidence, resolution_reason, status="resolved"):
        self.calls.append({
            "case_id": case_id, "final_label": final_label,
            "final_confidence": final_confidence, "resolution_reason": resolution_reason,
            "status": status,
        })
        return None


class TestResolveCase(unittest.TestCase):
    def test_resolve_case_calls_store(self):
        import asyncio
        store = ResolveFakeStore()
        tool = ResolveCase(deps=store)
        result = asyncio.run(tool.execute({
            "case_id": "c1", "final_label": "Tinba",
            "confidence": 0.9, "reason": "confirmed",
        }))
        self.assertEqual(len(store.calls), 1)
        self.assertEqual(store.calls[0], {
            "case_id": "c1", "final_label": "Tinba",
            "final_confidence": 0.9, "resolution_reason": "confirmed",
            "status": "resolved",
        })
        self.assertEqual(result, {"case_id": "c1", "status": "resolved", "final_label": "Tinba"})

    def test_rejects_blank_case_id_label_reason(self):
        import asyncio
        store = ResolveFakeStore()
        tool = ResolveCase(deps=store)
        base = {"case_id": "c1", "final_label": "Tinba", "confidence": 0.9, "reason": "ok"}
        for field in ("case_id", "final_label", "reason"):
            for blank in ("", "   "):
                args = dict(base)
                args[field] = blank
                with self.subTest(field=field, value=blank):
                    with self.assertRaises(ToolError):
                        asyncio.run(tool.execute(args))
        self.assertEqual(len(store.calls), 0)

    def test_rejects_confidence_out_of_range(self):
        import asyncio
        store = ResolveFakeStore()
        tool = ResolveCase(deps=store)
        for conf in (-0.1, 1.1, 1.5):
            with self.subTest(confidence=conf):
                with self.assertRaises(ToolError):
                    asyncio.run(tool.execute({
                        "case_id": "c1", "final_label": "Tinba",
                        "confidence": conf, "reason": "ok",
                    }))
        self.assertEqual(len(store.calls), 0)


class CorrectionFakeStore:
    def __init__(self, events):
        self._events = events
        self.inserted = []

    def list_case_events(self, case_id):
        return list(self._events)

    def insert_correction(self, record):
        self.inserted.append(record)


class TestRecordCorrection(unittest.TestCase):
    def _events(self, **event_overrides):
        default_event = {
            "event_id": "ev1", "edge_id": "edge1", "flow_id": "flow1",
            "event": {"edge_assessment": {"edge_label": "Unknown", "edge_confidence": 0.4}},
        }
        default_event.update(event_overrides)
        return [default_event]

    def test_records_correction_with_enriched_fields(self):
        import asyncio
        store = CorrectionFakeStore(self._events())
        tool = RecordCorrection(deps=store)
        result = asyncio.run(tool.execute({
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown",
            "reason": "evidence strong",
            "reasoning_trace": [{"step": 1, "finding": "beacon"}],
        }))
        self.assertEqual(len(store.inserted), 1)
        rec = store.inserted[0]
        self.assertEqual(rec["case_id"], "c1")
        self.assertEqual(rec["event_id"], "ev1")
        self.assertEqual(rec["edge_id"], "edge1")
        self.assertEqual(rec["flow_id"], "flow1")
        self.assertEqual(rec["edge_confidence"], 0.4)
        self.assertEqual(rec["central_label"], "Tinba")
        self.assertEqual(rec["edge_label"], "Unknown")
        self.assertEqual(rec["correction_reason"], "evidence strong")
        self.assertEqual(rec["initial_evidence_summary"]["reasoning_trace"], [{"step": 1, "finding": "beacon"}])
        self.assertEqual(rec["review_status"], "confirmed")
        self.assertIn("record_id", rec)
        self.assertIn("created_at", rec)
        self.assertIn("record_id", result)

    def test_returns_record_includes_reasoning_trace(self):
        import asyncio
        store = CorrectionFakeStore(self._events())
        tool = RecordCorrection(deps=store)
        trace = [{"step": 1, "finding": "beacon"}, {"step": 2, "thought": "history match"}]
        result = asyncio.run(tool.execute({
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown",
            "reason": "ok", "reasoning_trace": trace,
        }))
        self.assertEqual(result["initial_evidence_summary"]["reasoning_trace"], trace)

    def test_rejects_missing_event(self):
        import asyncio
        store = CorrectionFakeStore(self._events())
        tool = RecordCorrection(deps=store)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({
                "case_id": "c1", "event_id": "nope",
                "central_label": "Tinba", "edge_label": "Unknown", "reason": "ok",
            }))
        self.assertEqual(store.inserted, [])

    def test_rejects_blank_required_strings(self):
        import asyncio
        store = CorrectionFakeStore(self._events())
        tool = RecordCorrection(deps=store)
        base = {
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown", "reason": "ok",
        }
        for field in ("case_id", "event_id", "central_label", "edge_label", "reason"):
            for blank in ("", "   "):
                args = dict(base)
                args[field] = blank
                with self.subTest(field=field, value=blank):
                    with self.assertRaises(ToolError):
                        asyncio.run(tool.execute(args))
        self.assertEqual(store.inserted, [])

    def test_default_reasoning_trace_is_empty_list(self):
        import asyncio
        store = CorrectionFakeStore(self._events())
        tool = RecordCorrection(deps=store)
        asyncio.run(tool.execute({
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown", "reason": "ok",
        }))
        self.assertEqual(store.inserted[0]["initial_evidence_summary"]["reasoning_trace"], [])

    def test_handles_missing_flow_id_in_event(self):
        import asyncio
        events = [{"event_id": "ev1", "edge_id": "edge1",
                   "event": {"edge_assessment": {"edge_label": "Unknown"}}}]
        store = CorrectionFakeStore(events)
        tool = RecordCorrection(deps=store)
        asyncio.run(tool.execute({
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown", "reason": "ok",
        }))
        self.assertEqual(store.inserted[0]["flow_id"], "unknown-flow")

    def test_handles_malformed_event_payload(self):
        import asyncio
        events = [{"event_id": "ev1", "edge_id": "edge1", "flow_id": "flow1", "event": "not-a-dict"}]
        store = CorrectionFakeStore(events)
        tool = RecordCorrection(deps=store)
        asyncio.run(tool.execute({
            "case_id": "c1", "event_id": "ev1",
            "central_label": "Tinba", "edge_label": "Unknown", "reason": "ok",
        }))
        self.assertIsNone(store.inserted[0]["edge_confidence"])


if __name__ == "__main__":
    unittest.main()
