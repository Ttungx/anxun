import importlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

with patch("pathlib.Path.mkdir", return_value=None):
    main = importlib.import_module("app.main")


class ScenarioApiTests(unittest.TestCase):
    def setUp(self):
        main.scenario_run_store.clear()

    def test_list_scenarios_returns_manifest_summaries(self):
        response = main.list_scenarios()

        scenario_ids = {item["scenario_id"] for item in response}
        self.assertEqual(
            scenario_ids,
            {"apt-lateral", "evidence-thin", "false-positive"},
        )
        apt = next(item for item in response if item["scenario_id"] == "apt-lateral")
        self.assertEqual(apt["step_count"], 3)
        self.assertEqual(apt["expected_review_decision"], "confirm")
        self.assertEqual(apt["expected_action_types"], ["track_entity"])
        self.assertFalse(apt["requires_context_request"])

    def test_get_scenario_returns_manifest_detail(self):
        response = main.get_scenario("evidence-thin")

        self.assertEqual(response["scenario_id"], "evidence-thin")
        self.assertEqual(response["title"], "证据稀薄触发上下文回拉")
        self.assertEqual(len(response["steps"]), 2)
        self.assertTrue(response["expectations"]["requires_context_request"])

    def test_get_missing_scenario_returns_404(self):
        with self.assertRaises(main.HTTPException) as ctx:
            main.get_scenario("missing-scenario")

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.detail, "Scenario not found")

    def test_start_dry_run_returns_skipped_steps_and_expectation_report(self):
        response = main.start_scenario_dry_run("evidence-thin")

        self.assertEqual(response["scenario_id"], "evidence-thin")
        self.assertEqual(response["status"], "completed_dry_run")
        self.assertEqual(len(response["steps"]), 2)
        self.assertEqual(
            {step["status"] for step in response["steps"]},
            {"skipped_no_pcap"},
        )
        checks = {item["check_id"]: item for item in response["expectation_report"]}
        self.assertEqual(checks["expected_review_decision"]["status"], "dry_run_ready")
        self.assertEqual(checks["expected_action_types"]["status"], "dry_run_ready")
        self.assertEqual(checks["requires_context_request"]["status"], "dry_run_ready")

    def test_start_missing_scenario_returns_404(self):
        with self.assertRaises(main.HTTPException) as ctx:
            main.start_scenario_dry_run("missing-scenario")

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.detail, "Scenario not found")

    def test_get_scenario_run_returns_created_run(self):
        created = main.start_scenario_dry_run("false-positive")

        fetched = main.get_scenario_run(created["run_id"])

        self.assertEqual(fetched["run_id"], created["run_id"])
        self.assertEqual(fetched["scenario_id"], "false-positive")
        self.assertEqual(fetched["scenario_title"], "高熵良性流量误报澄清")

    def test_get_missing_scenario_run_returns_404(self):
        with self.assertRaises(main.HTTPException) as ctx:
            main.get_scenario_run("scenario-run-missing")

        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.detail, "Scenario run not found")


if __name__ == "__main__":
    unittest.main()
