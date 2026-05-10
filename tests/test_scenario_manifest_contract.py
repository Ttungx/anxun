"""Contract test for multi-edge scenario manifests.

Loads every JSON manifest under
``console/backend/app/scenarios/manifests/`` through the pydantic schema and
locks the demo-day shape:

* the three skeleton scenarios from the dev plan are present,
* every step references one of the configured target_edges,
* every expected action_type and review_decision is part of the shared
  collaboration vocabulary.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONSOLE_BACKEND_DIR = ROOT / "console" / "backend"
SCENARIOS_PKG_DIR = CONSOLE_BACKEND_DIR / "app" / "scenarios"
COLLABORATION_PATH = ROOT / "central-agent" / "app" / "collaboration.py"


def _load_scenarios_module():
    """Import ``app.scenarios.manifest_schema`` from the console backend tree."""
    console_backend_path = str(CONSOLE_BACKEND_DIR)
    sys.path[:] = [path for path in sys.path if path != console_backend_path]
    sys.path.insert(0, console_backend_path)
    # Force a fresh import so other test modules cannot poison this namespace.
    for cached in [name for name in sys.modules if name == "app" or name.startswith("app.")]:
        sys.modules.pop(cached, None)
    import importlib

    return importlib.import_module("app.scenarios")


def _load_collaboration_module():
    spec = importlib.util.spec_from_file_location(
        "tanwei_collaboration_for_scenarios", COLLABORATION_PATH
    )
    assert spec and spec.loader, f"Cannot load {COLLABORATION_PATH}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def manifests():
    scenarios = _load_scenarios_module()
    return scenarios.load_all_manifests()


@pytest.fixture(scope="module")
def collaboration():
    return _load_collaboration_module()


def test_skeleton_scenarios_are_present(manifests):
    scenario_ids = {manifest.scenario_id for manifest in manifests}
    expected = {"apt-lateral", "false-positive", "evidence-thin"}
    missing = expected - scenario_ids
    assert not missing, f"Missing skeleton scenarios: {sorted(missing)}"


def test_every_manifest_validates_through_schema(manifests):
    # The fixture already runs ``model_validate``; if the manifests directory
    # contained anything malformed, ``load_all_manifests`` would have raised.
    assert manifests, "No scenario manifests were loaded."


def test_every_step_references_a_declared_target_edge(manifests):
    for manifest in manifests:
        target_edges = set(manifest.target_edges)
        assert target_edges, f"Scenario {manifest.scenario_id} declares no target_edges."
        for step in manifest.steps:
            assert step.edge_id in target_edges, (
                f"Scenario {manifest.scenario_id} step {step.step_id!r} targets "
                f"edge {step.edge_id!r} which is not in target_edges {sorted(target_edges)}."
            )


def test_step_ids_are_unique_per_scenario(manifests):
    for manifest in manifests:
        seen: set[str] = set()
        for step in manifest.steps:
            assert step.step_id not in seen, (
                f"Duplicate step_id {step.step_id!r} in scenario {manifest.scenario_id}."
            )
            seen.add(step.step_id)


def test_expected_action_types_are_known(manifests, collaboration):
    known_actions = collaboration.all_action_types()
    for manifest in manifests:
        for action in manifest.expectations.expected_action_types:
            assert action in known_actions, (
                f"Scenario {manifest.scenario_id} expects unknown action_type {action!r}."
            )


def test_expected_review_decisions_are_known(manifests, collaboration):
    known_decisions = collaboration.all_review_decisions()
    for manifest in manifests:
        decision = manifest.expectations.expected_review_decision
        if decision is None:
            continue
        assert decision in known_decisions, (
            f"Scenario {manifest.scenario_id} expects unknown review decision {decision!r}."
        )


def test_evidence_thin_scenario_requires_context_request(manifests):
    by_id = {m.scenario_id: m for m in manifests}
    thin = by_id["evidence-thin"]
    assert thin.expectations.requires_context_request is True, (
        "evidence-thin scenario must require context_request to demonstrate the "
        "review-agent context loop."
    )


def test_apt_lateral_scenario_spans_multiple_edges(manifests):
    by_id = {m.scenario_id: m for m in manifests}
    apt = by_id["apt-lateral"]
    edges_used = {step.edge_id for step in apt.steps}
    assert len(edges_used) >= 2, (
        "apt-lateral scenario must cover ≥2 edges to demonstrate cross-edge correlation."
    )
