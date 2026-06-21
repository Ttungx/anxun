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


if __name__ == "__main__":
    unittest.main()
