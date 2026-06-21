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


if __name__ == "__main__":
    unittest.main()
