"""Shared collaboration vocabulary for the multi-agent pipeline.

This module is the single source of truth for the strings the central-agent,
edge-agent, console backend, and console frontend exchange about who did what
in a case. The values intentionally mirror the legacy literals already written
to the SQLite ``case_timeline`` table so that introducing this module never
requires a database migration. New entry types added here for future stages
(P1+) are reserved constants — code that does not yet emit them keeps working.

The frontend ships an equivalent module at
``console/frontend/src/lib/collaboration.ts``. The contract test in
``tests/test_collaboration_event_contract.py`` keeps the two in sync.
"""

from __future__ import annotations

from enum import Enum
from typing import Final


class AgentRole(str, Enum):
    """Logical role of an actor on the collaboration timeline."""

    CONSOLE = "console"
    EDGE = "edge"
    CENTRAL = "central"
    REVIEW = "review"
    ACTION = "action"


class TimelineEntryType(str, Enum):
    """Allowed values for ``case_timeline.entry_type``.

    The first block matches strings already written by the live code
    (``storage.py``, ``review_loop.py``, and Runner-backed review paths).
    The reserved block lists strings that newer stages are allowed to emit.
    """

    EVENT_INGESTED = "event_ingested"
    CONTEXT_REQUESTED = "context_requested"
    CONTEXT_RECEIVED = "context_received"
    CONTEXT_ATTACHED = "context_attached"
    CASE_REVIEWED = "case_reviewed"
    EDGE_ACTION_DISPATCHED = "edge_action_dispatched"
    TOOL_EXECUTED = "tool_executed"

    # Reserved for upcoming stages (P2 onwards). Not yet emitted by the code
    # base, but already part of the published vocabulary so that frontend
    # consumers and contract tests treat them as known.
    ACTION_ACKNOWLEDGED = "action_acknowledged"
    OBSERVATION_ADJUSTED = "observation_adjusted"
    CORRECTION_RECORDED = "correction_recorded"


class ActionType(str, Enum):
    """Action types that central-agent can dispatch to an edge."""

    INCREASE_OBSERVATION = "increase_observation"
    TRACK_ENTITY = "track_entity"
    # Reserved for P2 observation-policy expansion.
    EXTEND_WINDOW = "extend_window"
    RAISE_PRIORITY = "raise_priority"


class ReviewDecision(str, Enum):
    """Outcomes the review-agent can emit."""

    CONFIRM = "confirm"
    CORRECT = "correct"
    REQUEST_MORE_CONTEXT = "request_more_context"


# Subset that is already produced by the existing code paths. The contract
# test asserts every string in this set is referenced by the source tree, so
# accidentally renaming a literal anywhere will turn the test red.
LIVE_TIMELINE_ENTRY_TYPES: Final[frozenset[str]] = frozenset(
    {
        TimelineEntryType.EVENT_INGESTED.value,
        TimelineEntryType.CONTEXT_REQUESTED.value,
        TimelineEntryType.CONTEXT_RECEIVED.value,
        TimelineEntryType.CONTEXT_ATTACHED.value,
        TimelineEntryType.CASE_REVIEWED.value,
        TimelineEntryType.EDGE_ACTION_DISPATCHED.value,
        TimelineEntryType.TOOL_EXECUTED.value,
    }
)

LIVE_ACTION_TYPES: Final[frozenset[str]] = frozenset(
    {
        ActionType.INCREASE_OBSERVATION.value,
        ActionType.TRACK_ENTITY.value,
    }
)

LIVE_REVIEW_DECISIONS: Final[frozenset[str]] = frozenset(
    {
        ReviewDecision.CONFIRM.value,
        ReviewDecision.CORRECT.value,
        ReviewDecision.REQUEST_MORE_CONTEXT.value,
    }
)


def all_timeline_entry_types() -> frozenset[str]:
    return frozenset(item.value for item in TimelineEntryType)


def all_action_types() -> frozenset[str]:
    return frozenset(item.value for item in ActionType)


def all_review_decisions() -> frozenset[str]:
    return frozenset(item.value for item in ReviewDecision)


def all_agent_roles() -> frozenset[str]:
    return frozenset(item.value for item in AgentRole)
