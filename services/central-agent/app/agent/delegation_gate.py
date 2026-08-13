"""MS-07 Delegation Gate. Default deny. Does not spawn sub-agents."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Final

DELEGATION_ENABLED_DEFAULT: Final = "false"
REASON_DISABLED: Final = "DELEGATION_DISABLED"
REASON_DEFAULT_DENY: Final = "DELEGATION_DEFAULT_DENY"
REASON_EXPLICIT_ALLOW: Final = "DELEGATION_EXPLICIT_ALLOW"


@dataclass(frozen=True, slots=True)
class DelegationDecision:
    allow: bool
    reason: str
    role: str | None = None


def delegation_enabled() -> bool:
    return os.getenv("CENTRAL_DELEGATION_ENABLED", DELEGATION_ENABLED_DEFAULT).strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def evaluate_delegation(
    *,
    role: str | None = None,
    explicit_allow: bool = False,
) -> DelegationDecision:
    """Decide whether a sub-agent may be created. Default is deny."""
    if not delegation_enabled():
        return DelegationDecision(allow=False, reason=REASON_DISABLED, role=role)
    if explicit_allow:
        return DelegationDecision(allow=True, reason=REASON_EXPLICIT_ALLOW, role=role)
    return DelegationDecision(allow=False, reason=REASON_DEFAULT_DENY, role=role)
