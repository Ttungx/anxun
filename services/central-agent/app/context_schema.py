"""FND-03 internal reference-style context types (shadow only).

These types are target-oriented internal models. They are not the production
CaseViewBundle wire format and do not grant write authority.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .models import utc_now_iso

CONTEXT_COMPILER_VERSION = "context-compiler/shadow-v1"
POLICY_VERSION = "fnd03-crop-v1"


@dataclass
class EvidenceRef:
    source_type: str
    source_id: str
    path: str = ""
    case_id: str | None = None
    event_id: str | None = None
    edge_id: str | None = None
    observed_at: str | None = None
    recorded_at: str | None = None
    completeness: str = "partial"  # complete | partial | unknown

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OmissionRecord:
    path: str
    reason: str
    policy_version: str = POLICY_VERSION
    before_count: int | None = None
    after_count: int | None = None
    before_bytes: int | None = None
    after_bytes: int | None = None
    # Never store rejected raw content — only the field path and reason.
    denied_content_stored: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CropRecord:
    path: str
    reason: str
    before: int | str
    after: int | str
    policy_version: str = POLICY_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceCapsule:
    ref: EvidenceRef
    summary: dict[str, Any] = field(default_factory=dict)
    support_direction: str = "neutral"  # support | oppose | neutral
    omissions: list[OmissionRecord] = field(default_factory=list)
    followup_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref.to_dict(),
            "summary": dict(self.summary),
            "support_direction": self.support_direction,
            "omissions": [item.to_dict() for item in self.omissions],
            "followup_refs": [item.to_dict() for item in self.followup_refs],
        }


@dataclass
class ContextFrame:
    objective: str
    intent: str
    case_id: str
    items: list[dict[str, Any]] = field(default_factory=list)
    reference_map: dict[str, EvidenceRef] = field(default_factory=dict)
    capsules: list[EvidenceCapsule] = field(default_factory=list)
    crop_records: list[CropRecord] = field(default_factory=list)
    omission_records: list[OmissionRecord] = field(default_factory=list)
    budget: dict[str, Any] = field(default_factory=dict)
    compiler_version: str = CONTEXT_COMPILER_VERSION
    compiler_hash: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    shadow: bool = True
    read_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective": self.objective,
            "intent": self.intent,
            "case_id": self.case_id,
            "items": list(self.items),
            "reference_map": {key: ref.to_dict() for key, ref in self.reference_map.items()},
            "capsules": [cap.to_dict() for cap in self.capsules],
            "crop_records": [item.to_dict() for item in self.crop_records],
            "omission_records": [item.to_dict() for item in self.omission_records],
            "budget": dict(self.budget),
            "compiler_version": self.compiler_version,
            "compiler_hash": self.compiler_hash,
            "created_at": self.created_at,
            "shadow": self.shadow,
            "read_only": self.read_only,
        }

    def canonical_payload(self) -> dict[str, Any]:
        payload = self.to_dict()
        # Hash excludes volatile created_at so same input/compiler yields same hash.
        payload.pop("created_at", None)
        payload.pop("compiler_hash", None)
        return payload

    def compute_hash(self) -> str:
        canonical = json.dumps(
            self.canonical_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def seal(self) -> "ContextFrame":
        self.compiler_hash = self.compute_hash()
        return self
