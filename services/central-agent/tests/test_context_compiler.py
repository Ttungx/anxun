from __future__ import annotations

import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.context_compiler import (  # noqa: E402
    compile_context_frame_from_bundle,
    context_shadow_enabled,
)
from app.context_schema import ContextFrame, EvidenceRef  # noqa: E402
from app.memory_schema import CaseViewBundle, RecalledEvidence  # noqa: E402


def _bundle(**overrides) -> CaseViewBundle:
    base = {
        "case_id": "case-shadow-1",
        "case_header": {"case_id": "case-shadow-1", "status": "new"},
        "current_event": {
            "identity": {"event_id": "evt-1", "edge_id": "edge-a"},
            "edge_assessment": {"edge_label": "Botnet"},
            "payload_hex": "should-be-omitted",
        },
        "correlation_summary": {},
        "recent_timeline": [
            {"entry_type": "case_opened", "created_at": "2026-01-01T00:00:00Z", "payload": {"x": "y" * 600}}
        ],
        "recalled_evidence": [
            RecalledEvidence(
                case_id="case-other",
                event_id="evt-other",
                edge_id="edge-b",
                reported_at="2026-01-01T00:00:00Z",
                recall_reason="shared_dst_ip",
                recall_priority=1,
                signal_summary={"dst_ip": "1.1.1.1"},
                confidence=0.7,
            )
        ],
        "related_cases": [{"case_id": "case-other", "recall_reason": "shared_dst_ip"}],
        "retrieval_meta": {"degraded": False},
        "bundle_version": "case-view/v1",
    }
    base.update(overrides)
    return CaseViewBundle(**base)


def test_shadow_compiler_is_deterministic():
    bundle = _bundle()
    frame_a = compile_context_frame_from_bundle(bundle)
    frame_b = compile_context_frame_from_bundle(bundle)
    assert frame_a.compiler_hash == frame_b.compiler_hash
    assert frame_a.compiler_hash
    assert frame_a.shadow is True
    assert frame_a.read_only is True


def test_each_frame_item_has_reference():
    frame = compile_context_frame_from_bundle(_bundle())
    for item in frame.items:
        assert item["item_id"] in frame.reference_map
        assert isinstance(frame.reference_map[item["item_id"]], EvidenceRef)


def test_denied_raw_fields_omitted_without_storing_content():
    frame = compile_context_frame_from_bundle(_bundle())
    serialized = frame.to_dict()
    blob = str(serialized)
    assert "should-be-omitted" not in blob
    assert "payload_hex" not in blob.lower() or any(
        rec.path.endswith("payload_hex") for rec in frame.omission_records
    )
    assert any(rec.reason == "denied_raw_or_secret_field" for rec in frame.omission_records)
    assert all(rec.denied_content_stored is False for rec in frame.omission_records)


def test_crop_and_omission_records_present_for_long_strings():
    bundle = _bundle(
        recent_timeline=[{"entry_type": "case_opened", "created_at": "2026-01-01T00:00:00Z", "payload": {"x": "x" * 600}}],
        current_event={"identity": {"event_id": "evt-1", "edge_id": "edge-a"}, "edge_assessment": {"edge_label": "Botnet"}},
    )
    frame = compile_context_frame_from_bundle(bundle)
    assert any(rec.reason == "string_compact" for rec in frame.crop_records)
    assert any(rec.reason == "string_compact_omission" for rec in frame.omission_records)
    assert frame.budget["item_count"] == len(frame.items)
    assert frame.budget["omission_count"] == 1


def test_degraded_retrieval_is_explicit():
    frame = compile_context_frame_from_bundle(_bundle(retrieval_meta={"degraded": True}))
    assert any(rec.reason == "degraded_retrieval" for rec in frame.omission_records)
    assert frame.budget["retrieval_degraded"] is True


def test_shadow_feature_default_off():
    # Default production gate is off; tests may still call compiler directly.
    assert context_shadow_enabled() is False


def test_context_frame_seal_stable_without_created_at():
    frame = ContextFrame(objective="o", intent="i", case_id="c")
    frame.items = [{"item_id": "case", "kind": "case_header", "data": {}}]
    frame.reference_map = {
        "case": EvidenceRef(source_type="case", source_id="c", path="case_header", case_id="c")
    }
    h1 = frame.seal().compiler_hash
    frame.created_at = "2099-01-01T00:00:00Z"
    h2 = frame.compute_hash()
    assert h1 == h2
