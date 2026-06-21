"""Contract test for the multi-agent collaboration vocabulary.

Locks three things:

1. The Python source of truth at ``services/central-agent/app/collaboration.py``
   stays consistent with the strings the live code already writes into
   ``case_timeline``, ``ReviewLoop`` actions, and review decisions.
2. The TypeScript mirror at ``services/console/frontend/src/lib/collaboration.ts``
   declares the exact same value sets, so the frontend cockpit cannot drift.
3. Reserved entry types / action types added for upcoming stages stay
   declared in BOTH languages, even before any code emits them.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PY_MODULE_PATH = ROOT / "services" / "central-agent" / "app" / "collaboration.py"
TS_MODULE_PATH = ROOT / "services" / "console" / "frontend" / "src" / "lib" / "collaboration.ts"

CENTRAL_AGENT_SOURCES = [
    ROOT / "services" / "central-agent" / "app" / "review_loop.py",
    ROOT / "services" / "central-agent" / "app" / "storage.py",
    ROOT / "services" / "central-agent" / "app" / "workflows" / "review_nodes.py",
    ROOT / "services" / "central-agent" / "app" / "main.py",
    ROOT / "services" / "central-agent" / "app" / "agent" / "runner.py",
]


def _load_collaboration_module():
    spec = importlib.util.spec_from_file_location(
        "tanwei_collaboration_under_test", PY_MODULE_PATH
    )
    assert spec and spec.loader, f"Cannot load {PY_MODULE_PATH}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _ts_string_array(name: str, source: str) -> list[str]:
    """Extract the literal string array assigned to ``name`` in a TS module."""
    pattern = re.compile(
        rf"export\s+const\s+{re.escape(name)}\s*=\s*\[(?P<body>[^\]]*)\]\s*as\s*const",
        re.DOTALL,
    )
    match = pattern.search(source)
    assert match, f"Could not find `export const {name} = [...] as const` in TS source."
    body = match.group("body")
    return re.findall(r"'([^']+)'", body)


# --- Python side -----------------------------------------------------------


def test_python_module_exposes_expected_symbols():
    module = _load_collaboration_module()
    for symbol in (
        "AgentRole",
        "TimelineEntryType",
        "ActionType",
        "ReviewDecision",
        "LIVE_TIMELINE_ENTRY_TYPES",
        "LIVE_ACTION_TYPES",
        "LIVE_REVIEW_DECISIONS",
        "all_timeline_entry_types",
        "all_action_types",
        "all_review_decisions",
        "all_agent_roles",
    ):
        assert hasattr(module, symbol), f"collaboration.py missing {symbol}"


def test_live_set_is_subset_of_full_set():
    module = _load_collaboration_module()
    assert module.LIVE_TIMELINE_ENTRY_TYPES <= module.all_timeline_entry_types()
    assert module.LIVE_ACTION_TYPES <= module.all_action_types()
    assert module.LIVE_REVIEW_DECISIONS <= module.all_review_decisions()


def test_live_timeline_entry_types_match_emitted_literals():
    """Every live entry_type must literally appear in the central-agent code."""
    module = _load_collaboration_module()
    sources = "\n".join(_read_text(p) for p in CENTRAL_AGENT_SOURCES if p.exists())
    missing = []
    for value in module.LIVE_TIMELINE_ENTRY_TYPES:
        if f'"{value}"' not in sources and f"'{value}'" not in sources:
            missing.append(value)
    assert not missing, (
        "These declared LIVE_TIMELINE_ENTRY_TYPES are not emitted anywhere in "
        f"services/central-agent/app/*.py: {sorted(missing)}"
    )


def test_live_action_types_match_emitted_literals():
    module = _load_collaboration_module()
    review_loop = _read_text(ROOT / "services" / "central-agent" / "app" / "review_loop.py")
    missing = [
        value
        for value in module.LIVE_ACTION_TYPES
        if f'"{value}"' not in review_loop and f"'{value}'" not in review_loop
    ]
    assert not missing, (
        "These declared LIVE_ACTION_TYPES are not dispatched by review_loop.py: "
        f"{sorted(missing)}"
    )


def test_live_review_decisions_match_review_loop():
    module = _load_collaboration_module()
    review_loop = _read_text(ROOT / "services" / "central-agent" / "app" / "review_loop.py")
    for value in module.LIVE_REVIEW_DECISIONS:
        assert (
            f'"{value}"' in review_loop or f"'{value}'" in review_loop
        ), f"Review decision {value!r} not referenced in review_loop.py"


def test_reserved_entry_types_are_declared_for_upcoming_stages():
    module = _load_collaboration_module()
    full = module.all_timeline_entry_types()
    for reserved in ("action_acknowledged", "observation_adjusted", "correction_recorded"):
        assert reserved in full, (
            f"Reserved entry type {reserved!r} must stay declared in "
            "TimelineEntryType so frontend consumers can render it once emitted."
        )


def test_reserved_action_types_are_declared_for_upcoming_stages():
    module = _load_collaboration_module()
    full = module.all_action_types()
    for reserved in ("extend_window", "raise_priority"):
        assert reserved in full, (
            f"Reserved action type {reserved!r} must stay declared in ActionType."
        )


# --- TypeScript mirror -----------------------------------------------------


@pytest.fixture(scope="module")
def ts_source() -> str:
    return _read_text(TS_MODULE_PATH)


def test_ts_module_lists_all_python_timeline_entry_types(ts_source):
    module = _load_collaboration_module()
    ts_values = set(_ts_string_array("TIMELINE_ENTRY_TYPES", ts_source))
    py_values = module.all_timeline_entry_types()
    assert ts_values == set(py_values), (
        "TIMELINE_ENTRY_TYPES drift between Python and TypeScript.\n"
        f"only in python: {sorted(set(py_values) - ts_values)}\n"
        f"only in ts:     {sorted(ts_values - set(py_values))}"
    )


def test_ts_module_lists_all_python_action_types(ts_source):
    module = _load_collaboration_module()
    ts_values = set(_ts_string_array("ACTION_TYPES", ts_source))
    py_values = module.all_action_types()
    assert ts_values == set(py_values), (
        "ACTION_TYPES drift between Python and TypeScript.\n"
        f"only in python: {sorted(set(py_values) - ts_values)}\n"
        f"only in ts:     {sorted(ts_values - set(py_values))}"
    )


def test_ts_module_lists_all_python_review_decisions(ts_source):
    module = _load_collaboration_module()
    ts_values = set(_ts_string_array("REVIEW_DECISIONS", ts_source))
    py_values = module.all_review_decisions()
    assert ts_values == set(py_values), (
        "REVIEW_DECISIONS drift between Python and TypeScript.\n"
        f"only in python: {sorted(set(py_values) - ts_values)}\n"
        f"only in ts:     {sorted(ts_values - set(py_values))}"
    )


def test_ts_module_lists_all_python_agent_roles(ts_source):
    module = _load_collaboration_module()
    ts_values = set(_ts_string_array("AGENT_ROLES", ts_source))
    py_values = module.all_agent_roles()
    assert ts_values == set(py_values), (
        "AGENT_ROLES drift between Python and TypeScript.\n"
        f"only in python: {sorted(set(py_values) - ts_values)}\n"
        f"only in ts:     {sorted(ts_values - set(py_values))}"
    )
