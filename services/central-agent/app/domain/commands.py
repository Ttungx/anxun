from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


COMMAND_RESOLVE_CASE = "resolve_case"
COMMAND_REQUEST_HUMAN_REVIEW = "request_human_review"
COMMAND_SUBMIT_HUMAN_REVIEW = "submit_human_review"
COMMAND_DISPATCH_ACTION = "dispatch_action"

SUPPORTED_COMMANDS = frozenset(
    {
        COMMAND_RESOLVE_CASE,
        COMMAND_REQUEST_HUMAN_REVIEW,
        COMMAND_SUBMIT_HUMAN_REVIEW,
        COMMAND_DISPATCH_ACTION,
    }
)


@dataclass(frozen=True)
class DomainCommand:
    """Internal compatibility command. Wire/API shapes stay external."""

    command_type: str
    case_id: str
    actor: str = "system"
    role: str = "runtime"
    runtime: str = "central-agent"
    session_id: str | None = None
    command_id: str = field(default_factory=lambda: str(uuid4()))
    payload: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.command_type not in SUPPORTED_COMMANDS:
            raise ValueError(f"Unsupported domain command: {self.command_type}")


@dataclass
class DomainResult:
    """Structured result for callers that must not reverse-engineer traces."""

    ok: bool
    command_id: str
    command_type: str
    case_id: str
    status: str | None = None
    case_snapshot: dict[str, Any] | None = None
    timeline_refs: list[str] = field(default_factory=list)
    audit_refs: list[str] = field(default_factory=list)
    policy_decision: dict[str, Any] | None = None
    error: str | None = None
    error_code: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "command_id": self.command_id,
            "command_type": self.command_type,
            "case_id": self.case_id,
            "status": self.status,
            "case_snapshot": self.case_snapshot,
            "timeline_refs": list(self.timeline_refs),
            "audit_refs": list(self.audit_refs),
            "policy_decision": self.policy_decision,
            "error": self.error,
            "error_code": self.error_code,
            "extras": dict(self.extras),
        }
