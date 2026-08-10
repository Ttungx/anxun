from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from ..models import utc_now_iso

AUDIT_SCHEMA_VERSION = "1"
ALLOWED_ENTRY_TYPES = frozenset(
    {
        "domain_command",
        "case_reviewed",
        "correction_recorded",
        "tool_executed",
        "policy_dry_run",
        "session_checkpoint",
        "legacy_unlinked",
    }
)
ALLOWED_ROLES = frozenset(
    {
        "runtime",
        "review",
        "analyst",
        "batch",
        "agent",
        "system",
        "human",
        "legacy",
    }
)


@dataclass
class AuditEnvelope:
    """Schema-versioned audit envelope for domain commands.

    Hash-chain fields are additive. Historical rows may be marked
    ``legacy_unlinked`` without fabricating backfill integrity.
    """

    entry_id: str
    schema_version: str
    command_id: str | None
    entry_type: str
    actor: str
    role: str
    runtime: str
    case_id: str | None
    session_id: str | None
    occurred_at: str
    recorded_at: str
    payload_ref: dict[str, Any] = field(default_factory=dict)
    result_ref: dict[str, Any] = field(default_factory=dict)
    prev_hash: str | None = None
    entry_hash: str | None = None
    chain_status: str = "unlinked"  # unlinked | linked | legacy_unlinked

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_audit_envelope(
    *,
    entry_type: str,
    actor: str,
    role: str,
    runtime: str = "central-agent",
    case_id: str | None = None,
    session_id: str | None = None,
    command_id: str | None = None,
    payload_ref: dict[str, Any] | None = None,
    result_ref: dict[str, Any] | None = None,
    occurred_at: str | None = None,
    prev_hash: str | None = None,
    chain_status: str = "unlinked",
) -> AuditEnvelope:
    if entry_type not in ALLOWED_ENTRY_TYPES:
        raise ValueError(f"Unsupported audit entry_type: {entry_type}")
    if role not in ALLOWED_ROLES:
        raise ValueError(f"Unsupported audit role: {role}")

    now = utc_now_iso()
    envelope = AuditEnvelope(
        entry_id=str(uuid4()),
        schema_version=AUDIT_SCHEMA_VERSION,
        command_id=command_id,
        entry_type=entry_type,
        actor=actor,
        role=role,
        runtime=runtime,
        case_id=case_id,
        session_id=session_id,
        occurred_at=occurred_at or now,
        recorded_at=now,
        payload_ref=dict(payload_ref or {}),
        result_ref=dict(result_ref or {}),
        prev_hash=prev_hash,
        chain_status=chain_status if prev_hash else ("legacy_unlinked" if chain_status == "legacy_unlinked" else "unlinked"),
    )
    # Lightweight content fingerprint (not a full hash chain yet).
    import hashlib
    import json

    canonical = json.dumps(
        {
            "entry_id": envelope.entry_id,
            "schema_version": envelope.schema_version,
            "command_id": envelope.command_id,
            "entry_type": envelope.entry_type,
            "actor": envelope.actor,
            "role": envelope.role,
            "runtime": envelope.runtime,
            "case_id": envelope.case_id,
            "session_id": envelope.session_id,
            "occurred_at": envelope.occurred_at,
            "payload_ref": envelope.payload_ref,
            "result_ref": envelope.result_ref,
            "prev_hash": envelope.prev_hash,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    envelope.entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if envelope.prev_hash:
        envelope.chain_status = "linked"
    return envelope
