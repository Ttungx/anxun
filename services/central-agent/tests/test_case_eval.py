from __future__ import annotations

import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.case_eval import (  # noqa: E402
    load_fixtures,
    normalize_trace,
    score_mechanics,
)
from app.context_compiler import compile_context_frame_from_bundle  # noqa: E402
from app.memory_schema import CaseViewBundle, RecalledEvidence  # noqa: E402


FIXTURE_DIR = Path(__file__).resolve().parent / "case_eval" / "fixtures"


def _bundle_from_fixture_case_view(case_view: dict) -> CaseViewBundle:
    recalled = []
    for item in case_view.get("recalled_evidence") or []:
        if isinstance(item, dict) and item.get("event_id"):
            recalled.append(
                RecalledEvidence(
                    case_id=str(item.get("case_id") or "unknown"),
                    event_id=str(item["event_id"]),
                    edge_id=str(item.get("edge_id") or "unknown"),
                    reported_at=str(item.get("reported_at") or ""),
                    recall_reason=str(item.get("recall_reason") or ""),
                    recall_priority=int(item.get("recall_priority") or 4),
                    signal_summary=dict(item.get("signal_summary") or {}),
                    confidence=float(item.get("confidence") or 0.0),
                )
            )
    return CaseViewBundle(
        case_id=str(case_view["case_id"]),
        case_header=dict(case_view.get("case_header") or {}),
        current_event=dict(case_view.get("current_event") or {}),
        correlation_summary=dict(case_view.get("correlation_summary") or {}),
        recent_timeline=list(case_view.get("recent_timeline") or []),
        recalled_evidence=recalled,
        related_cases=list(case_view.get("related_cases") or []),
        retrieval_meta=dict(case_view.get("retrieval_meta") or {}),
        bundle_version=str(case_view.get("bundle_version") or "case-view/v1"),
    )


def test_fixtures_load_and_hash_stable():
    fixtures = load_fixtures(FIXTURE_DIR)
    assert len(fixtures) >= 5
    for fixture in fixtures:
        assert fixture.fixture_hash
        assert fixture.compute_hash() == fixture.fixture_hash


def test_fixture_tamper_detected(tmp_path: Path):
    fixtures = load_fixtures(FIXTURE_DIR)
    sample = fixtures[0].to_dict()
    sample["description"] = "tampered"
    path = tmp_path / "tampered.json"
    import json

    path.write_text(json.dumps(sample), encoding="utf-8")
    try:
        load_fixtures(tmp_path)
        assert False, "expected hash mismatch"
    except ValueError as exc:
        assert "hash mismatch" in str(exc)


def test_mechanics_scorer_on_shadow_frames():
    fixtures = {fx.fixture_id: fx for fx in load_fixtures(FIXTURE_DIR)}
    for fixture_id, fixture in fixtures.items():
        bundle = _bundle_from_fixture_case_view(fixture.case_view)
        frame = compile_context_frame_from_bundle(bundle)
        # Replay stability
        frame2 = compile_context_frame_from_bundle(bundle)
        assert frame.compiler_hash == frame2.compiler_hash

        if fixture_id == "ce-005-tool-permission":
            report = score_mechanics(
                fixture=fixture,
                frame=frame,
                trace=[{"step": 1, "tool": "resolve_case", "arguments": {}, "finding": {}}],
                terminal_category="completed",
            )
            assert report.mechanics_scores["tool_permission"] is False
            assert report.model_quality == "not-measured"
            assert report.agent_net_benefit == "blocked"
            continue

        report = score_mechanics(
            fixture=fixture,
            frame=frame,
            trace=[{"step": 1, "tool": "get_flow_intel", "arguments": {"case_id": "x"}, "finding": {}}],
            terminal_category=fixture.expected_terminal_category,
            degraded=fixture.expected_terminal_category == "degraded",
        )
        assert report.model_quality == "not-measured"
        assert report.agent_net_benefit == "blocked"
        assert report.mechanics_scores["forbidden_content_absent"] is True
        assert report.mechanics_scores["deterministic_output"] is True
        if fixture_id != "ce-005-tool-permission":
            assert report.passed is True


def test_normalize_trace_strips_thought_bodies():
    normalized = normalize_trace(
        [
            {
                "step": 1,
                "thought": "secret reasoning with api_key=abc",
                "tool": "get_flow_intel",
                "arguments": {"case_id": "c1", "raw": "no"},
                "finding": {"ok": True, "detail": "x"},
            }
        ]
    )
    assert normalized[0]["thought_chars"] > 0
    assert "secret reasoning" not in str(normalized)
    assert normalized[0]["argument_keys"] == ["case_id", "raw"]
