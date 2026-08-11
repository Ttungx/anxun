"""FND-03 shadow Context compiler.

Wraps ``build_case_view_bundle`` without copying retrieval/correlation owner
logic. Default mode is shadow / read-only / disabled for production runner
prompts.
"""

from __future__ import annotations

import os
from typing import Any

from .case_view import build_case_view_bundle
from .context_schema import (
    CONTEXT_COMPILER_VERSION,
    POLICY_VERSION,
    ContextFrame,
    CropRecord,
    EvidenceCapsule,
    EvidenceRef,
    OmissionRecord,
)
from .memory_schema import CaseViewBundle
from .security import is_denied_intel_field, normalize_field_name

SHADOW_ENABLED_DEFAULT = "false"

# Cropping thresholds for _sanitize — named so policy changes are single-site.
STRING_COMPACT_LIMIT = 500
LIST_TOP_K_LIMIT = 32


def context_shadow_enabled() -> bool:
    return os.getenv("CENTRAL_CONTEXT_SHADOW_ENABLED", SHADOW_ENABLED_DEFAULT).strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def compile_context_frame_from_bundle(
    bundle: CaseViewBundle,
    *,
    intent: str = "adjudicate",
    objective: str = "shadow-context-compile",
) -> ContextFrame:
    """Deterministically adapt a CaseViewBundle into a shadow ContextFrame."""
    crop_records: list[CropRecord] = []
    omission_records: list[OmissionRecord] = []
    reference_map: dict[str, EvidenceRef] = {}
    items: list[dict[str, Any]] = []
    capsules: list[EvidenceCapsule] = []

    case_ref = EvidenceRef(
        source_type="case",
        source_id=bundle.case_id,
        path="case_header",
        case_id=bundle.case_id,
        completeness="partial",
    )
    reference_map["case"] = case_ref
    items.append({"item_id": "case", "kind": "case_header", "data": dict(bundle.case_header)})

    event_id = ""
    if isinstance(bundle.current_event, dict):
        identity = bundle.current_event.get("identity") or {}
        if isinstance(identity, dict):
            event_id = str(identity.get("event_id") or "")
    event_ref = EvidenceRef(
        source_type="event",
        source_id=event_id or bundle.case_id,
        path="current_event",
        case_id=bundle.case_id,
        event_id=event_id or None,
        completeness="partial",
    )
    reference_map["current_event"] = event_ref
    compacted_event, event_crops, event_omissions = _sanitize_and_record(
        bundle.current_event,
        path="current_event",
    )
    crop_records.extend(event_crops)
    omission_records.extend(event_omissions)
    items.append({"item_id": "current_event", "kind": "event", "data": compacted_event})

    # Timeline top-k already applied by build_case_view_bundle; record budget.
    timeline = list(bundle.recent_timeline or [])
    crop_records.append(
        CropRecord(
            path="recent_timeline",
            reason="case_view_timeline_limit",
            before=len(timeline),
            after=len(timeline),
            policy_version=POLICY_VERSION,
        )
    )
    for index, entry in enumerate(timeline):
        item_id = f"timeline:{index}"
        ref = EvidenceRef(
            source_type="timeline",
            source_id=str(entry.get("created_at") or index),
            path=f"recent_timeline[{index}]",
            case_id=bundle.case_id,
            recorded_at=str(entry.get("created_at") or "") or None,
            completeness="partial",
        )
        reference_map[item_id] = ref
        clean_entry, entry_crops, entry_omissions = _sanitize_and_record(
            entry,
            path=f"recent_timeline[{index}]",
        )
        crop_records.extend(entry_crops)
        omission_records.extend(entry_omissions)
        items.append({"item_id": item_id, "kind": "timeline", "data": clean_entry})

    for index, evidence in enumerate(bundle.recalled_evidence or []):
        item_id = f"recalled:{index}"
        if hasattr(evidence, "to_dict"):
            payload = evidence.to_dict()
        elif isinstance(evidence, dict):
            payload = dict(evidence)
        else:
            payload = {"repr": str(evidence)}
        ref = EvidenceRef(
            source_type="recalled_evidence",
            source_id=str(payload.get("event_id") or index),
            path=f"recalled_evidence[{index}]",
            case_id=str(payload.get("case_id") or "") or None,
            event_id=str(payload.get("event_id") or "") or None,
            edge_id=str(payload.get("edge_id") or "") or None,
            observed_at=str(payload.get("reported_at") or "") or None,
            completeness="partial",
        )
        reference_map[item_id] = ref
        clean_payload, ev_crops, ev_omissions = _sanitize_and_record(
            payload,
            path=f"recalled_evidence[{index}]",
        )
        crop_records.extend(ev_crops)
        omission_records.extend(ev_omissions)
        items.append({"item_id": item_id, "kind": "recalled_evidence", "data": clean_payload})
        capsules.append(
            EvidenceCapsule(
                ref=ref,
                summary={
                    "recall_reason": clean_payload.get("recall_reason"),
                    "confidence": clean_payload.get("confidence"),
                    "signal_summary": clean_payload.get("signal_summary") or {},
                },
                support_direction="neutral",
                omissions=list(ev_omissions),
            )
        )

    related = list(bundle.related_cases or [])
    crop_records.append(
        CropRecord(
            path="related_cases",
            reason="case_view_related_cases_limit",
            before=len(related),
            after=len(related),
            policy_version=POLICY_VERSION,
        )
    )
    for index, related_case in enumerate(related):
        item_id = f"related:{index}"
        ref = EvidenceRef(
            source_type="related_case",
            source_id=str((related_case or {}).get("case_id") or index),
            path=f"related_cases[{index}]",
            case_id=str((related_case or {}).get("case_id") or "") or None,
            completeness="partial",
        )
        reference_map[item_id] = ref
        items.append({"item_id": item_id, "kind": "related_case", "data": dict(related_case or {})})

    retrieval_meta = dict(bundle.retrieval_meta or {})
    if retrieval_meta.get("degraded"):
        omission_records.append(
            OmissionRecord(
                path="retrieval",
                reason="degraded_retrieval",
                policy_version=POLICY_VERSION,
            )
        )

    frame = ContextFrame(
        objective=objective,
        intent=intent,
        case_id=bundle.case_id,
        items=items,
        reference_map=reference_map,
        capsules=capsules,
        crop_records=crop_records,
        omission_records=omission_records,
        budget={
            "item_count": len(items),
            "reference_count": len(reference_map),
            "capsule_count": len(capsules),
            "crop_count": len(crop_records),
            "omission_count": len(omission_records),
            "compiler_version": CONTEXT_COMPILER_VERSION,
            "bundle_version": getattr(bundle, "bundle_version", None),
            "retrieval_degraded": bool(retrieval_meta.get("degraded")),
        },
        shadow=True,
        read_only=True,
    )
    return frame.seal()


def compile_context_frame(
    store: Any,
    case_id: str,
    *,
    intent: str = "adjudicate",
    objective: str = "shadow-context-compile",
    exclude_event_id: str | None = None,
) -> tuple[CaseViewBundle, ContextFrame]:
    """Build current bundle and shadow frame from the same store input.

    Shadow compile never writes to the database and never auto-calls
    FetchEdgeContext / edge network APIs — it only reuses store-backed
    ``build_case_view_bundle``.
    """
    bundle = build_case_view_bundle(
        store,
        case_id,
        exclude_event_id=exclude_event_id,
    )
    frame = compile_context_frame_from_bundle(
        bundle,
        intent=intent,
        objective=objective,
    )
    return bundle, frame


def _sanitize_and_record(
    value: Any,
    *,
    path: str,
) -> tuple[Any, list[CropRecord], list[OmissionRecord]]:
    crops: list[CropRecord] = []
    omissions: list[OmissionRecord] = []
    cleaned = _sanitize(value, path=path, crops=crops, omissions=omissions)
    return cleaned, crops, omissions


def _sanitize(
    value: Any,
    *,
    path: str,
    crops: list[CropRecord],
    omissions: list[OmissionRecord],
) -> Any:
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, nested in value.items():
            child_path = f"{path}.{key}"
            normalized = normalize_field_name(str(key))
            if is_denied_intel_field(normalized, nested):
                omissions.append(
                    OmissionRecord(
                        path=child_path,
                        reason="denied_raw_payload_scalar"
                        if normalized == "payload"
                        else "denied_raw_or_secret_field",
                        policy_version=POLICY_VERSION,
                        denied_content_stored=False,
                    )
                )
                continue
            clean[str(key)] = _sanitize(
                nested,
                path=child_path,
                crops=crops,
                omissions=omissions,
            )
        return clean
    if isinstance(value, list):
        limited = value[:LIST_TOP_K_LIMIT]
        if len(value) > len(limited):
            crops.append(
                CropRecord(
                    path=path,
                    reason="list_top_k",
                    before=len(value),
                    after=len(limited),
                    policy_version=POLICY_VERSION,
                )
            )
            omissions.append(
                OmissionRecord(
                    path=path,
                    reason="list_top_k_omission",
                    before_count=len(value),
                    after_count=len(limited),
                    policy_version=POLICY_VERSION,
                    denied_content_stored=False,
                )
            )
        return [
            _sanitize(item, path=f"{path}[{index}]", crops=crops, omissions=omissions)
            for index, item in enumerate(limited)
        ]
    if isinstance(value, str):
        if len(value) > STRING_COMPACT_LIMIT:
            crops.append(
                CropRecord(
                    path=path,
                    reason="string_compact",
                    before=len(value),
                    after=STRING_COMPACT_LIMIT,
                    policy_version=POLICY_VERSION,
                )
            )
            omissions.append(
                OmissionRecord(
                    path=path,
                    reason="string_compact_omission",
                    before_bytes=len(value.encode("utf-8")),
                    after_bytes=len(value[:STRING_COMPACT_LIMIT].encode("utf-8")),
                    policy_version=POLICY_VERSION,
                    denied_content_stored=False,
                )
            )
            return value[:STRING_COMPACT_LIMIT]
        return value
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    return text[:500]
