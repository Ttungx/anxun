"""Multi-edge demo scenario library.

Each manifest under ``manifests/`` describes how to play a scripted test
traffic story across one or more edge agents and what collaboration outcome
the central-agent is expected to reach. Scenarios are first-class so that the
frontend cockpit can advertise them, the console backend can orchestrate
them, and contract tests can lock in their structure.
"""

from .manifest_schema import (
    DEFAULT_MANIFESTS_DIR,
    ScenarioExpectations,
    ScenarioManifest,
    ScenarioStep,
    iter_manifest_paths,
    load_manifest,
    load_all_manifests,
)
from .dry_run import (
    ScenarioRunStore,
    build_dry_run,
    dry_run_step,
    expectation_report,
    scenario_detail,
    scenario_summary,
)

__all__ = [
    "DEFAULT_MANIFESTS_DIR",
    "ScenarioExpectations",
    "ScenarioManifest",
    "ScenarioStep",
    "iter_manifest_paths",
    "load_manifest",
    "load_all_manifests",
    "ScenarioRunStore",
    "build_dry_run",
    "dry_run_step",
    "expectation_report",
    "scenario_detail",
    "scenario_summary",
]
