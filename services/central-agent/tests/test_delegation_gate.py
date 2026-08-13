from __future__ import annotations

import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.agent.delegation_gate import (  # noqa: E402
    REASON_DEFAULT_DENY,
    REASON_DISABLED,
    REASON_EXPLICIT_ALLOW,
    delegation_enabled,
    evaluate_delegation,
)


def test_delegation_default_off() -> None:
    os.environ.pop("CENTRAL_DELEGATION_ENABLED", None)
    assert delegation_enabled() is False
    decision = evaluate_delegation(role="critic")
    assert decision.allow is False
    assert decision.reason == REASON_DISABLED
    assert decision.role == "critic"


def test_enabled_still_denies_without_explicit_allow() -> None:
    os.environ["CENTRAL_DELEGATION_ENABLED"] = "true"
    try:
        decision = evaluate_delegation(role="correlation")
        assert decision.allow is False
        assert decision.reason == REASON_DEFAULT_DENY
    finally:
        os.environ.pop("CENTRAL_DELEGATION_ENABLED", None)


def test_explicit_allow_only_when_enabled() -> None:
    os.environ.pop("CENTRAL_DELEGATION_ENABLED", None)
    blocked = evaluate_delegation(explicit_allow=True, role="critic")
    assert blocked.allow is False
    assert blocked.reason == REASON_DISABLED
    os.environ["CENTRAL_DELEGATION_ENABLED"] = "true"
    try:
        allowed = evaluate_delegation(explicit_allow=True, role="critic")
        assert allowed.allow is True
        assert allowed.reason == REASON_EXPLICIT_ALLOW
        assert allowed.role == "critic"
    finally:
        os.environ.pop("CENTRAL_DELEGATION_ENABLED", None)
