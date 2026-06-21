import asyncio
import os
import unittest

from app.agent.intent_router import IntentRouter, IntentConfig


class TestIntentRouter(unittest.TestCase):
    def test_adjudicate_has_write_tools(self):
        config = IntentRouter().route("adjudicate")
        self.assertIsInstance(config, IntentConfig)
        self.assertIn("resolve_case", config.allowed_tools)
        self.assertIn("dispatch_edge_action", config.allowed_tools)
        self.assertIn("record_correction", config.allowed_tools)

    def test_adjudicate_has_all_read_tools(self):
        config = IntentRouter().route("adjudicate")
        for tool in ("get_flow_intel", "get_correlation", "fetch_edge_context",
                     "search_threat_history", "get_edge_posture"):
            self.assertIn(tool, config.allowed_tools)

    def test_investigate_has_no_write_tools(self):
        config = IntentRouter().route("investigate")
        for write_tool in ("resolve_case", "dispatch_edge_action", "record_correction"):
            self.assertNotIn(write_tool, config.allowed_tools)
        self.assertIn("search_threat_history", config.allowed_tools)
        self.assertIn("get_correlation", config.allowed_tools)

    def test_advise_has_no_write_tools(self):
        config = IntentRouter().route("advise")
        for write_tool in ("resolve_case", "dispatch_edge_action", "record_correction"):
            self.assertNotIn(write_tool, config.allowed_tools)

    def test_adjudicate_prompt_mentions_edge_priority_and_confirm(self):
        config = IntentRouter().route("adjudicate")
        prompt_lower = config.system_prompt.lower()
        self.assertIn("confirm", prompt_lower)
        self.assertIn("edge", prompt_lower)

    def test_investigate_prompt_mentions_cross_case(self):
        config = IntentRouter().route("investigate")
        self.assertIn("cross", config.system_prompt.lower())

    def test_advise_prompt_mentions_posture(self):
        config = IntentRouter().route("advise")
        self.assertIn("posture", config.system_prompt.lower())

    def test_context_budget_env_override(self):
        os.environ["CENTRAL_AGENT_CONTEXT_BUDGET"] = "5"
        try:
            config = IntentRouter().route("adjudicate")
            self.assertEqual(config.context_budget, 5)
        finally:
            del os.environ["CENTRAL_AGENT_CONTEXT_BUDGET"]

    def test_max_iterations_env_override(self):
        os.environ["CENTRAL_AGENT_MAX_ITERATIONS"] = "12"
        try:
            config = IntentRouter().route("investigate")
            self.assertEqual(config.max_iter, 12)
        finally:
            del os.environ["CENTRAL_AGENT_MAX_ITERATIONS"]

    def test_unknown_intent_raises(self):
        with self.assertRaises(ValueError):
            IntentRouter().route("nonexistent")

    def test_env_override_is_not_shared_across_intents(self):
        os.environ["CENTRAL_AGENT_CONTEXT_BUDGET"] = "7"
        os.environ["CENTRAL_AGENT_MAX_ITERATIONS"] = "9"
        try:
            adj = IntentRouter().route("adjudicate")
            inv = IntentRouter().route("investigate")
            adv = IntentRouter().route("advise")
            for cfg in (adj, inv, adv):
                self.assertEqual(cfg.context_budget, 7)
                self.assertEqual(cfg.max_iter, 9)
        finally:
            del os.environ["CENTRAL_AGENT_CONTEXT_BUDGET"]
            del os.environ["CENTRAL_AGENT_MAX_ITERATIONS"]


from app.agent.result import (
    AgentResult,
    to_review_response,
    to_chat_response,
    to_analysis_response,
)


class TestAgentResultMapping(unittest.TestCase):
    def _result(self, **kw):
        base = dict(
            intent="adjudicate", decision="confirm", final_label="Tinba",
            confidence=0.9, reason="ok", reasoning_trace=[], analysis={},
            context_budget_used=0, iterations=1, degraded=False,
        )
        base.update(kw)
        return AgentResult(**base)

    def test_to_review_response_keeps_contract(self):
        r = self._result()
        out = to_review_response(r, case_id="c1", context={"review_scope": "single_edge"})
        self.assertEqual(out["case_id"], "c1")
        self.assertEqual(out["decision"], "confirm")
        self.assertEqual(out["final_label"], "Tinba")
        self.assertEqual(out["final_confidence"], 0.9)
        self.assertEqual(out["reason"], "ok")
        self.assertEqual(out["context"], {"review_scope": "single_edge"})

    def test_to_chat_response_contract(self):
        r = self._result(intent="advise", decision=None, final_label=None,
                         confidence=None, reason="reply text")
        out = to_chat_response(r)
        self.assertIn("message_id", out)
        self.assertEqual(out["reply"], "reply text")
        self.assertEqual(out["analysis"], None)
        self.assertIn("timestamp", out)
        self.assertIsInstance(out["message_id"], str)
        self.assertIsInstance(out["timestamp"], str)

    def test_to_chat_response_includes_analysis_when_present(self):
        r = self._result(intent="advise", decision=None, final_label=None,
                         confidence=None, reason="see analysis",
                         analysis={"summary": "s"})
        out = to_chat_response(r)
        self.assertEqual(out["analysis"], {"summary": "s"})

    def test_to_analysis_response_contract(self):
        r = self._result(
            intent="investigate", decision=None, final_label=None, confidence=None,
            reason="",
            analysis={"summary": "s", "findings": ["f"], "recommended_actions": ["a"],
                      "confidence_notes": "n", "model": "gpt-4o-mini"},
        )
        out = to_analysis_response(r, edge_ids=["e1"], analyzed_report_count=3)
        self.assertIn("analysis_id", out)
        self.assertEqual(out["scope"], "network")
        self.assertEqual(out["edge_ids"], ["e1"])
        self.assertEqual(out["analyzed_report_count"], 3)
        self.assertIsNone(out["provider_response_id"])
        self.assertEqual(out["model"], "gpt-4o-mini")
        self.assertEqual(out["analysis"]["summary"], "s")
        self.assertEqual(out["analysis"]["findings"], ["f"])
        self.assertEqual(out["analysis"]["recommended_actions"], ["a"])
        self.assertEqual(out["analysis"]["confidence_notes"], "n")
        self.assertEqual(out["source_reports"], [])

    def test_to_analysis_response_defaults_missing_analysis_keys(self):
        r = self._result(intent="investigate", decision=None, final_label=None,
                         confidence=None, reason="", analysis={})
        out = to_analysis_response(r, edge_ids=["e1"], analyzed_report_count=0)
        self.assertEqual(out["analysis"]["summary"], "")
        self.assertEqual(out["analysis"]["findings"], [])
        self.assertEqual(out["analysis"]["recommended_actions"], [])
        self.assertEqual(out["analysis"]["confidence_notes"], "")
        self.assertIsNone(out["model"])

    def test_to_analysis_response_single_edge_scope(self):
        r = self._result(intent="investigate", decision=None, final_label=None,
                         confidence=None, reason="", analysis={})
        out = to_analysis_response(r, edge_ids=["e1"], analyzed_report_count=1, scope="edge")
        self.assertEqual(out["scope"], "edge")

    def test_agent_result_defaults(self):
        r = AgentResult(intent="advise", decision=None, final_label=None,
                        confidence=None, reason="x")
        self.assertEqual(r.reasoning_trace, [])
        self.assertEqual(r.analysis, {})
        self.assertEqual(r.context_budget_used, 0)
        self.assertEqual(r.iterations, 0)
        self.assertFalse(r.degraded)


import json
from unittest.mock import AsyncMock, MagicMock
from pydantic import BaseModel as _BaseModel

from app.agent.runner import CentralAgentRunner
from app.agent.tools.base import BaseTool
from app.llm_client import ChatResult, ToolCall, ToolCallFunction


class _NoopParams(_BaseModel):
    pass


class NoopTool(BaseTool):
    name = "noop"
    description = "noop"
    params_model = _NoopParams

    async def execute_validated(self, **kwargs):
        return {"ok": True}


def _tool_call(name, args=None):
    return ToolCall(
        id="c1", type="function",
        function=ToolCallFunction(name=name, arguments=json.dumps(args or {})),
    )


class TestCentralAgentRunner(unittest.TestCase):
    def _make_runner(self, llm_responses, store=None, deps=None):
        llm = MagicMock()
        llm.chat = AsyncMock(side_effect=llm_responses)
        llm.configured = True
        registry = MagicMock()
        registry.schemas_for = MagicMock(return_value=[])
        registry.get = MagicMock(return_value=None)
        store_mock = store or MagicMock()
        store_mock.append_timeline_entry = MagicMock()
        return CentralAgentRunner(
            llm_client=llm, tool_registry=registry,
            intent_router=None, store=store_mock, deps=deps,
        )

    def test_loop_ends_when_no_tool_calls(self):
        runner = self._make_runner([
            ChatResult(content="done", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id=None))
        self.assertEqual(result.reason, "done")
        self.assertEqual(result.iterations, 1)
        self.assertFalse(result.degraded)

    def test_loop_executes_tool_then_ends(self):
        # Use a whitelisted read-only tool name so the tool is actually executed.
        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("get_flow_intel")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="finished", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id="c1"))
        self.assertEqual(result.reason, "finished")
        self.assertEqual(result.iterations, 2)
        # trace recorded the tool execution step
        self.assertTrue(
            any(entry.get("tool") == "get_flow_intel" for entry in result.reasoning_trace)
        )

    def test_max_iter_timeout_finalize(self):
        looping = ChatResult(content=None, tool_calls=[_tool_call("noop")], model="m",
                             provider_response_id="r", raw_message={"role": "assistant"})
        runner = self._make_runner([looping] * 20)
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        runner._intent_router = MagicMock()
        runner._intent_router.route = MagicMock(return_value=MagicMock(
            max_iter=3, context_budget=3,
            allowed_tools={"noop"}, system_prompt="x",
        ))
        result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id="c1"))
        self.assertTrue(result.degraded)
        self.assertEqual(result.iterations, 3)

    def test_tool_not_in_whitelist_returns_error_not_executed(self):
        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("resolve_case")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="ok", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        # registry.get should NOT be called for a non-whitelisted tool
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id=None))
        # advise has no write tools -> resolve_case rejected
        self.assertEqual(result.reason, "ok")
        runner.tool_registry.get.assert_not_called()
        rejected = [e for e in result.reasoning_trace if e.get("tool") == "resolve_case"]
        self.assertTrue(rejected)
        self.assertIn("tool_not_allowed", str(rejected[0]["finding"]))

    def test_tool_execution_failure_is_captured_not_raised(self):
        # Use a whitelisted read-only tool name so we reach the execution path.
        class BoomTool(BaseTool):
            name = "get_flow_intel"
            description = "boom"
            params_model = _NoopParams

            async def execute_validated(self, **kwargs):
                raise RuntimeError("kaboom")

        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("get_flow_intel")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="recovered", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        runner.tool_registry.get = MagicMock(return_value=BoomTool(deps=None))
        result = asyncio.run(runner.run("advise", {"message": "hi"}, case_id=None))
        self.assertEqual(result.reason, "recovered")
        boom_entry = next(
            e for e in result.reasoning_trace if e.get("tool") == "get_flow_intel"
        )
        self.assertIn("tool_execution_failed", str(boom_entry["finding"]))

    def test_fetch_edge_context_decrements_budget(self):
        # Track budget via the returned _budget_after in trace.
        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("fetch_edge_context")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="done", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        result = asyncio.run(runner.run("adjudicate", {"x": 1}, case_id=None))
        self.assertEqual(result.reason, "done")
        self.assertEqual(result.context_budget_used, 1)

    def test_fetch_edge_context_exhausts_budget_returns_error(self):
        # Force context_budget=0 so the first fetch is rejected and not executed.
        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("fetch_edge_context")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="done", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ])
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        runner._intent_router = MagicMock()
        runner._intent_router.route = MagicMock(return_value=MagicMock(
            max_iter=5, context_budget=0,
            allowed_tools={"fetch_edge_context"}, system_prompt="x",
        ))
        result = asyncio.run(runner.run("adjudicate", {"x": 1}, case_id=None))
        self.assertEqual(result.reason, "done")
        self.assertEqual(result.context_budget_used, 0)
        runner.tool_registry.get.assert_not_called()
        fetch_entry = next(
            e for e in result.reasoning_trace if e.get("tool") == "fetch_edge_context"
        )
        self.assertIn("context_budget_exhausted", str(fetch_entry["finding"]))

    def test_audit_writes_timeline_when_case_id_present(self):
        store = MagicMock()
        store.append_timeline_entry = MagicMock()
        runner = self._make_runner([
            ChatResult(content=None, tool_calls=[_tool_call("noop")], model="m",
                       provider_response_id="r",
                       raw_message={"role": "assistant", "tool_calls": []}),
            ChatResult(content="done", tool_calls=None, model="m",
                       provider_response_id="r", raw_message={}),
        ], store=store)
        runner.tool_registry.get = MagicMock(return_value=NoopTool(deps=None))
        asyncio.run(runner.run("advise", {"message": "hi"}, case_id="c1"))
        store.append_timeline_entry.assert_called()
        # entry_type passed positionally as 2nd arg
        args, _ = store.append_timeline_entry.call_args
        self.assertEqual(args[1], "tool_executed")


import os
import tempfile

from app.agent.conversation_store import ConversationStore


class TestConversationStore(unittest.TestCase):
    def setUp(self):
        # NamedTemporaryFile(delete=False) + manual unlink in tearDown to avoid
        # Windows file-lock teardown issues (WinError 32).
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db_path = path
        self.store = ConversationStore(path)
        self.store.initialize()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except OSError:
            pass

    def test_append_and_load_history(self):
        conv_id = "conv-1"
        self.store.append(conv_id, role="user", content="hi")
        self.store.append(conv_id, role="assistant", content="hello")
        history = self.store.load(conv_id, limit=10)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[0]["content"], "hi")
        self.assertEqual(history[1]["role"], "assistant")

    def test_load_respects_limit(self):
        for i in range(10):
            self.store.append("c2", role="user", content=str(i))
        history = self.store.load("c2", limit=3)
        self.assertEqual(len(history), 3)
        # limit returns the LATEST 3 in chronological order: "7","8","9"
        self.assertEqual([h["content"] for h in history], ["7", "8", "9"])

    def test_load_default_limit(self):
        for i in range(25):
            self.store.append("c3", role="user", content=str(i))
        history = self.store.load("c3")
        self.assertEqual(len(history), 20)

    def test_new_conversation_empty(self):
        self.assertEqual(self.store.load("nope"), [])

    def test_conversations_are_isolated(self):
        self.store.append("a", role="user", content="in-a")
        self.store.append("b", role="user", content="in-b")
        self.assertEqual(len(self.store.load("a")), 1)
        self.assertEqual(self.store.load("a")[0]["content"], "in-a")

    def test_initialize_is_idempotent(self):
        # Calling initialize twice must not error (CREATE TABLE IF NOT EXISTS).
        self.store.initialize()
        self.store.append("c4", role="user", content="ok")
        self.assertEqual(len(self.store.load("c4")), 1)


if __name__ == "__main__":
    unittest.main()
