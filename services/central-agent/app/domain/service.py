from __future__ import annotations

import logging
import os
from typing import Any

from .audit import build_audit_envelope
from .commands import (
    COMMAND_DISPATCH_ACTION,
    COMMAND_REQUEST_HUMAN_REVIEW,
    COMMAND_RESOLVE_CASE,
    COMMAND_SUBMIT_HUMAN_REVIEW,
    DomainCommand,
    DomainResult,
)
from .policy import ResolutionPolicy

logger = logging.getLogger("central-agent.domain")


def domain_feature_enabled(name: str, default: str = "true") -> bool:
    env_name = f"CENTRAL_DOMAIN_{name.upper()}_ENABLED"
    return os.getenv(env_name, default).strip().lower() in {"1", "true", "yes", "on"}


class DomainCommandService:
    """Compatibility command seam over current store write methods.

    When feature gates are off, callers may still invoke legacy store methods
    directly. When on, HTTP/batch/tool paths should enter here so writes share
    one audit/policy dry-run envelope without changing external API results.
    """

    def __init__(
        self,
        store: Any,
        *,
        policy: ResolutionPolicy | None = None,
        policy_dry_run: bool | None = None,
        policy_enforce: bool | None = None,
        audit_enabled: bool | None = None,
    ) -> None:
        self.store = store
        self.policy = policy or ResolutionPolicy()
        self.policy_dry_run = (
            policy_dry_run
            if policy_dry_run is not None
            else domain_feature_enabled("POLICY_DRY_RUN", "true")
        )
        self.policy_enforce = (
            policy_enforce
            if policy_enforce is not None
            else domain_feature_enabled("POLICY_ENFORCE", "false")
        )
        self.audit_enabled = (
            audit_enabled
            if audit_enabled is not None
            else domain_feature_enabled("AUDIT", "true")
        )

    def execute(self, command: DomainCommand) -> DomainResult:
        handlers = {
            COMMAND_RESOLVE_CASE: self._resolve_case,
            COMMAND_REQUEST_HUMAN_REVIEW: self._request_human_review,
            COMMAND_SUBMIT_HUMAN_REVIEW: self._submit_human_review,
            COMMAND_DISPATCH_ACTION: self._dispatch_action_record,
        }
        handler = handlers.get(command.command_type)
        if handler is None:
            return DomainResult(
                ok=False,
                command_id=command.command_id,
                command_type=command.command_type,
                case_id=command.case_id,
                error=f"unsupported command {command.command_type}",
                error_code="DOMAIN_COMMAND_UNSUPPORTED",
            )
        try:
            return handler(command)
        except Exception as exc:  # noqa: BLE001 — surface as DomainResult
            logger.exception("domain command failed: %s", command.command_type)
            return DomainResult(
                ok=False,
                command_id=command.command_id,
                command_type=command.command_type,
                case_id=command.case_id,
                error=str(exc),
                error_code="DOMAIN_COMMAND_FAILED",
            )

    def _resolve_case(self, command: DomainCommand) -> DomainResult:
        payload = command.payload
        case = self.store.get_case(command.case_id)
        proposed = {
            "final_label": payload.get("final_label"),
            "final_confidence": payload.get("final_confidence", payload.get("confidence")),
            "resolution_reason": payload.get("resolution_reason", payload.get("reason")),
            "status": payload.get("status", "resolved"),
        }
        policy_decision = None
        if self.policy_dry_run or self.policy_enforce:
            decision = self.policy.evaluate(
                case_snapshot=case,
                proposed=proposed,
                evidence_refs=list(payload.get("evidence_refs") or []),
                actor=command.actor,
                capability="resolve",
            )
            policy_decision = decision.to_dict()
            if self.policy_dry_run:
                self._record_policy_dry_run(command, policy_decision)
            if self.policy_enforce and not decision.allow:
                return DomainResult(
                    ok=False,
                    command_id=command.command_id,
                    command_type=command.command_type,
                    case_id=command.case_id,
                    status=(case or {}).get("status") if isinstance(case, dict) else None,
                    case_snapshot=case if isinstance(case, dict) else None,
                    policy_decision=policy_decision,
                    error="; ".join(decision.reasons) or "policy denied resolve",
                    error_code="DOMAIN_POLICY_DENIED",
                )

        # FND-02: dry-run never blocks legacy-compatible production writes.
        # Only pass status when non-default so legacy stubs/callers that omit
        # the keyword keep working (store default is already "resolved").
        resolve_kwargs: dict[str, Any] = {
            "final_label": str(proposed["final_label"]),
            "final_confidence": float(proposed["final_confidence"]),
            "resolution_reason": str(proposed["resolution_reason"]),
        }
        status = str(proposed.get("status") or "resolved")
        if status != "resolved":
            resolve_kwargs["status"] = status
        self.store.resolve_case(command.case_id, **resolve_kwargs)
        snapshot = self.store.get_case(command.case_id) or {}
        audit_ref = self._record_command_audit(
            command,
            result_ref={"status": snapshot.get("status"), "final_label": snapshot.get("final_label")},
        )
        return DomainResult(
            ok=True,
            command_id=command.command_id,
            command_type=command.command_type,
            case_id=command.case_id,
            status=snapshot.get("status"),
            case_snapshot=snapshot,
            audit_refs=[audit_ref] if audit_ref else [],
            policy_decision=policy_decision,
        )

    def _request_human_review(self, command: DomainCommand) -> DomainResult:
        payload = command.payload
        case = self.store.get_case(command.case_id)
        policy_decision = None
        if self.policy_dry_run or self.policy_enforce:
            decision = self.policy.evaluate(
                case_snapshot=case,
                proposed={
                    "final_label": "needs_human_review",
                    "final_confidence": 0.0,
                    "resolution_reason": payload.get("reason"),
                },
                evidence_refs=list(payload.get("evidence_refs") or []),
                actor=command.actor,
                capability="request_human_review",
            )
            policy_decision = decision.to_dict()
            if self.policy_dry_run:
                self._record_policy_dry_run(command, policy_decision)
            if self.policy_enforce and not decision.allow:
                return DomainResult(
                    ok=False,
                    command_id=command.command_id,
                    command_type=command.command_type,
                    case_id=command.case_id,
                    status=(case or {}).get("status") if isinstance(case, dict) else None,
                    case_snapshot=case if isinstance(case, dict) else None,
                    policy_decision=policy_decision,
                    error="; ".join(decision.reasons) or "policy denied review request",
                    error_code="DOMAIN_POLICY_DENIED",
                )

        updated = self.store.mark_case_for_human_review(
            command.case_id,
            reason=str(payload.get("reason") or ""),
            requested_by=str(payload.get("requested_by") or command.actor),
        )
        audit_ref = self._record_command_audit(
            command,
            result_ref={"status": updated.get("status") if isinstance(updated, dict) else None},
        )
        return DomainResult(
            ok=True,
            command_id=command.command_id,
            command_type=command.command_type,
            case_id=command.case_id,
            status=(updated or {}).get("status") if isinstance(updated, dict) else "needs_human_review",
            case_snapshot=updated if isinstance(updated, dict) else self.store.get_case(command.case_id),
            audit_refs=[audit_ref] if audit_ref else [],
            policy_decision=policy_decision,
            extras={"case": updated},
        )

    def _submit_human_review(self, command: DomainCommand) -> DomainResult:
        """Submit human review: insert correction + resolve + timeline.

        Callers that need custom correction payloads may pre-insert and only
        use resolve via COMMAND_RESOLVE_CASE; this handler covers the common
        HTTP path when correction_payload is provided.
        """
        payload = command.payload
        case = self.store.get_case(command.case_id)
        proposed = {
            "final_label": payload.get("final_label"),
            "final_confidence": payload.get("final_confidence"),
            "resolution_reason": payload.get("reason"),
            "status": payload.get("status", "resolved"),
        }
        policy_decision = None
        if self.policy_dry_run or self.policy_enforce:
            decision = self.policy.evaluate(
                case_snapshot=case,
                proposed=proposed,
                evidence_refs=list(payload.get("evidence_refs") or []),
                actor=command.actor,
                capability="human_review",
            )
            policy_decision = decision.to_dict()
            if self.policy_dry_run:
                self._record_policy_dry_run(command, policy_decision)
            if self.policy_enforce and not decision.allow:
                return DomainResult(
                    ok=False,
                    command_id=command.command_id,
                    command_type=command.command_type,
                    case_id=command.case_id,
                    status=(case or {}).get("status") if isinstance(case, dict) else None,
                    case_snapshot=case if isinstance(case, dict) else None,
                    policy_decision=policy_decision,
                    error="; ".join(decision.reasons) or "policy denied human review",
                    error_code="DOMAIN_POLICY_DENIED",
                )

        correction_payload = payload.get("correction_payload")
        if isinstance(correction_payload, dict):
            self.store.insert_correction(correction_payload)

        resolve_kwargs: dict[str, Any] = {
            "final_label": str(proposed["final_label"]),
            "final_confidence": float(proposed["final_confidence"] or 1.0),
            "resolution_reason": str(proposed["resolution_reason"]),
        }
        status = str(proposed.get("status") or "resolved")
        if status != "resolved":
            resolve_kwargs["status"] = status
        self.store.resolve_case(command.case_id, **resolve_kwargs)
        timeline_payload = payload.get("timeline_payload")
        if isinstance(timeline_payload, dict):
            self.store.append_timeline_entry(
                command.case_id,
                str(payload.get("timeline_entry_type") or "correction_recorded"),
                timeline_payload,
                agent_role=str(payload.get("agent_role") or "review"),
            )
        snapshot = self.store.get_case(command.case_id) or {}
        audit_ref = self._record_command_audit(
            command,
            result_ref={"status": snapshot.get("status"), "final_label": snapshot.get("final_label")},
        )
        return DomainResult(
            ok=True,
            command_id=command.command_id,
            command_type=command.command_type,
            case_id=command.case_id,
            status=snapshot.get("status"),
            case_snapshot=snapshot,
            audit_refs=[audit_ref] if audit_ref else [],
            policy_decision=policy_decision,
            extras={"correction": correction_payload},
        )

    def _dispatch_action_record(self, command: DomainCommand) -> DomainResult:
        """Record-side of dispatch only; actual edge HTTP remains with EdgeClient.

        This keeps action vocabulary and ledger writes on the command seam
        without owning the network call.
        """
        payload = command.payload
        recorder = getattr(self.store, "record_action_dispatch", None)
        action_id = None
        if callable(recorder):
            action_id = recorder(
                case_id=command.case_id,
                edge_id=str(payload.get("edge_id") or ""),
                event_id=payload.get("event_id"),
                action_type=str(payload.get("action_type") or ""),
                payload=dict(payload.get("action_payload") or {}),
                runtime=command.runtime,
            )
        audit_ref = self._record_command_audit(
            command,
            result_ref={"action_id": action_id, "action_type": payload.get("action_type")},
        )
        snapshot = self.store.get_case(command.case_id)
        return DomainResult(
            ok=True,
            command_id=command.command_id,
            command_type=command.command_type,
            case_id=command.case_id,
            status=(snapshot or {}).get("status") if isinstance(snapshot, dict) else None,
            case_snapshot=snapshot if isinstance(snapshot, dict) else None,
            audit_refs=[audit_ref] if audit_ref else [],
            extras={"action_id": action_id},
        )

    def _record_policy_dry_run(self, command: DomainCommand, decision: dict[str, Any]) -> None:
        if not self.audit_enabled:
            return
        try:
            envelope = build_audit_envelope(
                entry_type="policy_dry_run",
                actor=command.actor,
                role=command.role if command.role in {"runtime", "review", "analyst", "batch", "agent", "system", "human", "legacy"} else "system",
                runtime=command.runtime,
                case_id=command.case_id,
                session_id=command.session_id,
                command_id=command.command_id,
                payload_ref={"command_type": command.command_type},
                result_ref=decision,
            )
            writer = getattr(self.store, "insert_domain_audit", None)
            if callable(writer):
                writer(envelope.to_dict())
            # Policy dry-run stays off the product timeline so legacy
            # case_reviewed / correction_recorded semantics remain stable.
        except Exception:
            logger.debug("policy dry-run audit failed", exc_info=True)

    def _record_command_audit(
        self,
        command: DomainCommand,
        *,
        result_ref: dict[str, Any],
    ) -> str | None:
        if not self.audit_enabled:
            return None
        try:
            role = command.role if command.role in {
                "runtime", "review", "analyst", "batch", "agent", "system", "human", "legacy"
            } else "system"
            envelope = build_audit_envelope(
                entry_type="domain_command",
                actor=command.actor,
                role=role,
                runtime=command.runtime,
                case_id=command.case_id,
                session_id=command.session_id,
                command_id=command.command_id,
                payload_ref={
                    "command_type": command.command_type,
                    "keys": sorted(command.payload.keys()),
                },
                result_ref=result_ref,
            )
            writer = getattr(self.store, "insert_domain_audit", None)
            if callable(writer):
                writer(envelope.to_dict())
            return envelope.entry_id
        except Exception:
            logger.debug("domain command audit failed", exc_info=True)
            return None
