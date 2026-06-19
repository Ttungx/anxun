"""Contract: the Python models and shared vocabulary all advertise the same
collaboration metadata fields that the cockpit will consume.

The cockpit UI needs these fields to render agent-role badges, runtime toggles,
and the actions state machine; renaming any of them silently would break the
front end. This test locks the shape of:

* ``CaseTimelineEntry``
* ``CaseActionRecord``
* ``CaseDetailResponse`` (top-level runtime + decision_trace + actions)
* The shared ``AgentRole`` / ``TimelineEntryType`` / ``ActionType`` enums

so that P2+ refactors must update this contract deliberately.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CENTRAL_AGENT_DIR = ROOT / "services" / "central-agent"
COLLABORATION_PATH = CENTRAL_AGENT_DIR / "app" / "collaboration.py"


@pytest.fixture(autouse=True)
def _isolate_app_namespace():
    """Keep the ``app`` namespace loads in this file from leaking to sibling
    test files that expect ``app`` to point at a different service tree."""
    saved_path = list(sys.path)
    saved_modules = {
        name: module for name, module in sys.modules.items() if name == "app" or name.startswith("app.")
    }
    for name in list(saved_modules):
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        sys.path[:] = saved_path
        for name in [mod for mod in sys.modules if mod == "app" or mod.startswith("app.")]:
            sys.modules.pop(name, None)
        sys.modules.update(saved_modules)


def _load_central_module(name: str):
    """Import an ``app.*`` module from the central-agent service tree."""
    central_path = str(CENTRAL_AGENT_DIR)
    sys.path[:] = [path for path in sys.path if path != central_path]
    sys.path.insert(0, central_path)
    for cached in [mod for mod in sys.modules if mod == "app" or mod.startswith("app.")]:
        sys.modules.pop(cached, None)
    return importlib.import_module(name)


def _load_collaboration():
    spec = importlib.util.spec_from_file_location(
        "tanwei_collaboration_metadata_contract", COLLABORATION_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_case_timeline_entry_carries_agent_role_and_runtime():
    models = _load_central_module("app.models")
    fields = models.CaseTimelineEntry.model_fields
    assert "agent_role" in fields, "CaseTimelineEntry must expose agent_role"
    assert "runtime" in fields, "CaseTimelineEntry must expose runtime"
    assert "timeline_id" in fields
    assert "entry_type" in fields
    assert "payload" in fields


def test_case_action_record_exposes_state_machine_fields():
    models = _load_central_module("app.models")
    fields = models.CaseActionRecord.model_fields
    required = {
        "action_id",
        "case_id",
        "edge_id",
        "action_type",
        "status",
        "runtime",
        "payload",
        "dispatched_at",
        "ack_at",
        "applied_at",
        "expires_at",
        "response",
        "ack_payload",
    }
    missing = required - set(fields)
    assert not missing, f"CaseActionRecord missing fields: {sorted(missing)}"


def test_case_detail_response_exposes_collaboration_metadata():
    main = _load_central_module("app.main")
    fields = main.CaseDetailResponse.model_fields
    for required in ("runtime", "decision_trace", "actions", "timeline", "review"):
        assert required in fields, f"CaseDetailResponse missing field {required!r}"


def test_ack_request_allows_applied_and_ack_payload():
    models = _load_central_module("app.models")
    request = models.ActionAckRequest(applied=True, ack_payload={"window_seconds": 120})
    assert request.applied is True
    assert request.ack_payload == {"window_seconds": 120}


def test_collaboration_roles_cover_all_agents_used_by_central_agent():
    collaboration = _load_collaboration()
    roles = collaboration.all_agent_roles()
    # Every agent_role that the central-agent writes to timeline entries or the
    # cockpit expects must be in the shared vocabulary.
    for role in ("edge", "review", "action"):
        assert role in roles, f"agent_role {role!r} missing from shared vocabulary"


def test_timeline_entry_type_vocabulary_covers_cockpit_ack_events():
    collaboration = _load_collaboration()
    full = collaboration.all_timeline_entry_types()
    # P1 introduces writes for these entry types via the /actions/:aid/ack endpoint.
    for reserved in ("action_acknowledged", "observation_adjusted"):
        assert reserved in full, (
            f"{reserved!r} must stay declared in TimelineEntryType so the cockpit "
            "can render the action state machine."
        )
