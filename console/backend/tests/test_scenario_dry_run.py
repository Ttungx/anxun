import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.scenarios.manifest_schema import load_all_manifests


class ScenarioDryRunTests(unittest.TestCase):
    def _manifest(self, scenario_id: str):
        return next(item for item in load_all_manifests() if item.scenario_id == scenario_id)

    def test_scenario_summary_projects_manifest_for_library_cards(self):
        from app.scenarios.dry_run import scenario_summary

        summary = scenario_summary(self._manifest("apt-lateral"))

        self.assertEqual(summary["scenario_id"], "apt-lateral")
        self.assertEqual(summary["step_count"], 3)
        self.assertEqual(summary["expected_review_decision"], "confirm")
        self.assertEqual(summary["expected_action_types"], ["track_entity"])
        self.assertFalse(summary["requires_context_request"])

    def test_scenario_detail_returns_manifest_dictionary(self):
        from app.scenarios.dry_run import scenario_detail

        detail = scenario_detail(self._manifest("evidence-thin"))

        self.assertEqual(detail["scenario_id"], "evidence-thin")
        self.assertEqual(detail["title"], "证据稀薄触发上下文回拉")
        self.assertEqual(len(detail["steps"]), 2)
        self.assertTrue(detail["expectations"]["requires_context_request"])

    def test_build_dry_run_marks_skeleton_steps_as_skipped_no_pcap(self):
        from app.scenarios.dry_run import build_dry_run

        run = build_dry_run(self._manifest("evidence-thin"))

        self.assertTrue(run["run_id"].startswith("scenario-run-"))
        self.assertEqual(run["scenario_id"], "evidence-thin")
        self.assertEqual(run["status"], "completed_dry_run")
        self.assertEqual(len(run["steps"]), 2)
        self.assertEqual(
            {step["status"] for step in run["steps"]},
            {"skipped_no_pcap"},
        )
        self.assertIn("dry-run only", run["steps"][0]["dry_run_note"])

    def test_expectation_report_maps_declared_expectations_to_dry_run_ready(self):
        from app.scenarios.dry_run import expectation_report

        checks = {item["check_id"]: item for item in expectation_report(self._manifest("evidence-thin"))}

        self.assertEqual(checks["expected_review_decision"]["status"], "dry_run_ready")
        self.assertEqual(checks["expected_action_types"]["status"], "dry_run_ready")
        self.assertEqual(checks["requires_context_request"]["status"], "dry_run_ready")
        self.assertEqual(checks["min_cross_edge_signal_count"]["status"], "not_applicable")

    def test_scenario_run_store_returns_created_runs(self):
        from app.scenarios.dry_run import ScenarioRunStore

        store = ScenarioRunStore()

        created = store.create(self._manifest("false-positive"))
        fetched = store.get(created["run_id"])

        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["run_id"], created["run_id"])
        self.assertEqual(fetched["scenario_id"], "false-positive")
        self.assertEqual(fetched["scenario_title"], "高熵良性流量误报澄清")

        store.clear()
        self.assertIsNone(store.get(created["run_id"]))


if __name__ == "__main__":
    unittest.main()
