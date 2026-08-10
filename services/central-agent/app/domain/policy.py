from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ResolutionPolicyDecision:
    allow: bool
    decision: str  # allow | deny | missing_requirements
    reasons: list[str] = field(default_factory=list)
    missing_requirements: list[str] = field(default_factory=list)
    policy_version: str = "fnd02-dry-run-v1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ResolutionPolicy:
    """Pure evaluator for proposed case resolution.

    Production write paths remain legacy-compatible: dry-run records the
    decision but does not block existing resolve/review flows in FND-02.
    """

    version = "fnd02-dry-run-v1"

    def evaluate(
        self,
        *,
        case_snapshot: dict[str, Any] | None,
        proposed: dict[str, Any],
        evidence_refs: list[str] | None = None,
        actor: str = "system",
        capability: str = "resolve",
    ) -> ResolutionPolicyDecision:
        reasons: list[str] = []
        missing: list[str] = []
        evidence_refs = list(evidence_refs or [])

        if not case_snapshot:
            missing.append("case_snapshot")
            return ResolutionPolicyDecision(
                allow=False,
                decision="missing_requirements",
                reasons=["case snapshot is required"],
                missing_requirements=missing,
                policy_version=self.version,
            )

        current_status = str(case_snapshot.get("status") or "")
        final_label = str(proposed.get("final_label") or "").strip()
        reason = str(proposed.get("resolution_reason") or proposed.get("reason") or "").strip()
        confidence = proposed.get("final_confidence", proposed.get("confidence"))

        if not final_label:
            missing.append("final_label")
        if not reason:
            missing.append("resolution_reason")
        if confidence is None:
            missing.append("final_confidence")
        else:
            try:
                conf = float(confidence)
                if conf < 0.0 or conf > 1.0:
                    reasons.append("final_confidence must be within [0, 1]")
            except (TypeError, ValueError):
                reasons.append("final_confidence must be numeric")

        if capability not in {"resolve", "human_review", "request_human_review", "dispatch_action"}:
            reasons.append(f"unknown capability: {capability}")

        if current_status in {"resolved", "dismissed"} and capability == "resolve":
            reasons.append(f"case already terminal with status={current_status}")

        if not evidence_refs and capability in {"resolve", "human_review"}:
            # Soft requirement in dry-run: record missing, still allow legacy path.
            missing.append("evidence_refs")
            reasons.append("no evidence_refs supplied (dry-run advisory)")

        if not actor:
            missing.append("actor")

        if missing and any(item in missing for item in ("final_label", "resolution_reason", "final_confidence", "case_snapshot", "actor")):
            return ResolutionPolicyDecision(
                allow=False,
                decision="missing_requirements",
                reasons=reasons or ["required fields missing"],
                missing_requirements=missing,
                policy_version=self.version,
            )

        if reasons and "already terminal" in " ".join(reasons):
            return ResolutionPolicyDecision(
                allow=False,
                decision="deny",
                reasons=reasons,
                missing_requirements=missing,
                policy_version=self.version,
            )

        return ResolutionPolicyDecision(
            allow=True,
            decision="allow",
            reasons=reasons or ["legacy-compatible allow"],
            missing_requirements=missing,
            policy_version=self.version,
        )
