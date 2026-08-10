"""Central Domain Foundation (FND-02).

Compatibility command seam, Investigation Session, Resolution Policy dry-run,
audit envelope, and deterministic egress policy. This package does **not**
cut over the target Case/Incident state machine.
"""

from __future__ import annotations

from .audit import AuditEnvelope, build_audit_envelope
from .commands import DomainCommand, DomainResult
from .egress import EgressPolicy, get_egress_policy
from .policy import ResolutionPolicy, ResolutionPolicyDecision
from .service import DomainCommandService, domain_feature_enabled
from .session import InvestigationSession, SessionStore

__all__ = [
    "AuditEnvelope",
    "DomainCommand",
    "DomainCommandService",
    "DomainResult",
    "EgressPolicy",
    "InvestigationSession",
    "ResolutionPolicy",
    "ResolutionPolicyDecision",
    "SessionStore",
    "build_audit_envelope",
    "domain_feature_enabled",
    "get_egress_policy",
]
