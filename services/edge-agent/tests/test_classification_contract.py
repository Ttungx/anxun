"""Tests for the edge classification JSON contract."""

import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.classification_contract import (
    ALLOWED_LABELS,
    ClassificationParseResult,
    build_classification_prompt,
    parse_classification_response,
)


# ------------------------------------------------------------------
# parse_classification_response
# ------------------------------------------------------------------


class TestParseClassificationResponse:
    def test_accepts_valid_json(self):
        response = '{"label":"Exploit","confidence":0.88,"rationale":"SMB exploit pattern","evidence_signals":["dst_port_445"]}'
        result = parse_classification_response(response)

        assert isinstance(result, ClassificationParseResult)
        assert result.label == "Exploit"
        assert result.confidence == 0.88
        assert result.rationale == "SMB exploit pattern"
        assert result.evidence_signals == ["dst_port_445"]
        assert result.parse_status == "ok"
        assert result.guardrail_candidate is False

    def test_downgrades_non_json_to_suspicious(self):
        result = parse_classification_response("Classification: not normal")

        assert result.label == "Suspicious"
        assert result.parse_status == "parse_failed"
        assert result.guardrail_candidate is True
        assert result.confidence is None
        assert "non-JSON" in result.rationale

    def test_downgrades_invalid_label_to_suspicious(self):
        response = '{"label":"Ransomware","confidence":0.9,"rationale":"test"}'
        result = parse_classification_response(response)

        assert result.label == "Suspicious"
        assert result.parse_status == "invalid_label"
        assert result.guardrail_candidate is True

    def test_handles_missing_label_field(self):
        response = '{"confidence":0.5,"rationale":"no label field"}'
        result = parse_classification_response(response)

        assert result.label == "Suspicious"
        assert result.parse_status == "invalid_label"
        assert result.guardrail_candidate is True

    def test_handles_missing_confidence_gracefully(self):
        response = '{"label":"Scan","rationale":"port sweep"}'
        result = parse_classification_response(response)

        assert result.label == "Scan"
        assert result.confidence is None
        assert result.parse_status == "ok"

    def test_normal_label_sets_guardrail_candidate(self):
        response = '{"label":"Normal","confidence":0.95,"rationale":"benign traffic"}'
        result = parse_classification_response(response)

        assert result.label == "Normal"
        assert result.guardrail_candidate is True
        assert result.parse_status == "ok"

    def test_non_normal_label_clears_guardrail_candidate(self):
        response = '{"label":"DDoS","confidence":0.8,"rationale":"flood detected"}'
        result = parse_classification_response(response)

        assert result.label == "DDoS"
        assert result.guardrail_candidate is False

    def test_raw_response_is_preserved_truncated(self):
        long_response = '{"label":"C2","confidence":0.7,"rationale":"' + "x" * 500 + '"}'
        result = parse_classification_response(long_response)

        assert len(result.raw_response) <= 300
        assert result.raw_response.startswith('{"label":"C2"')

    def test_evidence_signals_filters_empty_strings(self):
        response = '{"label":"Malware","confidence":0.6,"rationale":"test","evidence_signals":["sig1","","sig2"]}'
        result = parse_classification_response(response)

        assert result.evidence_signals == ["sig1", "sig2"]

    def test_missing_evidence_signals_defaults_to_empty_list(self):
        response = '{"label":"Scan","confidence":0.4,"rationale":"port scan"}'
        result = parse_classification_response(response)

        assert result.evidence_signals == []

    def test_normalizes_lowercase_malware_label(self):
        response = '{"label":"malware","confidence":0.7,"rationale":"lowercase"}'
        result = parse_classification_response(response)

        assert result.label == "Malware"
        assert result.parse_status == "ok"

    def test_normalizes_mailware_typo_to_malware(self):
        response = '{"label":"mailware","confidence":0.7,"rationale":"typo"}'
        result = parse_classification_response(response)

        assert result.label == "Malware"
        assert result.parse_status == "ok"

    def test_normalizes_c_and_c_to_c2(self):
        response = '{"label":"C&C","confidence":0.7,"rationale":"legacy alias"}'
        result = parse_classification_response(response)

        assert result.label == "C2"
        assert result.parse_status == "ok"

    def test_normalizes_other_to_suspicious(self):
        response = '{"label":"Other","confidence":0.7,"rationale":"legacy alias"}'
        result = parse_classification_response(response)

        assert result.label == "Suspicious"
        assert result.parse_status == "ok"

    def test_normalizes_botnet_to_malware(self):
        response = '{"label":"Botnet","confidence":0.7,"rationale":"legacy alias"}'
        result = parse_classification_response(response)

        assert result.label == "Malware"
        assert result.parse_status == "ok"

    def test_all_allowed_labels_parse_correctly(self):
        for label in ALLOWED_LABELS:
            response = f'{{"label":"{label}","confidence":0.5,"rationale":"test"}}'
            result = parse_classification_response(response)
            assert result.label == label, f"Failed for label: {label}"
            assert result.parse_status == "ok"


# ------------------------------------------------------------------
# parse_classification_response — tolerance for small-LLM output
# (markdown fences, prose wrapping, max_tokens truncation)
# ------------------------------------------------------------------


class TestParseClassificationResponseTolerance:
    def test_recovers_label_from_truncated_json(self):
        # truncated mid-object by a tight max_tokens budget — the label is
        # still recoverable and must NOT silently become Suspicious.
        response = '{"label":"Scan","confidence":0.4,"rationale":"por'
        result = parse_classification_response(response)

        assert result.label == "Scan"
        assert result.confidence == 0.4
        assert result.parse_status == "parse_incomplete"
        assert result.guardrail_candidate is True

    def test_recovers_label_from_truncated_missing_brace(self):
        response = '{"label":"Malware","confidence":0.9'
        result = parse_classification_response(response)

        assert result.label == "Malware"
        assert result.parse_status == "parse_incomplete"
        assert result.guardrail_candidate is True

    def test_strips_markdown_json_fence(self):
        response = '```json\n{"label":"Normal","confidence":0.95}\n```'
        result = parse_classification_response(response)

        assert result.label == "Normal"
        assert result.confidence == 0.95
        # clean JSON after fence stripping is a successful (not incomplete) parse
        assert result.parse_status == "ok"
        assert result.guardrail_candidate is True

    def test_extracts_json_from_surrounding_prose(self):
        response = (
            'Here is the classification:\n'
            '{"label":"C2","confidence":0.8,"rationale":"beaconing"}\n'
            'Done.'
        )
        result = parse_classification_response(response)

        assert result.label == "C2"
        assert result.confidence == 0.8
        assert result.parse_status == "ok"

    def test_truncated_normal_label_is_guardrail_candidate(self):
        # a truncated output that recovers to Normal should still be flagged
        # for guardrail review (parse was incomplete).
        response = '{"label":"Normal","confidence":0.9'
        result = parse_classification_response(response)

        assert result.label == "Normal"
        assert result.parse_status == "parse_incomplete"
        assert result.guardrail_candidate is True

    def test_pure_prose_still_parse_failed(self):
        # truly unparseable output stays parse_failed (not parse_incomplete).
        result = parse_classification_response("just some words, no braces at all")

        assert result.parse_status == "parse_failed"
        assert result.label == "Suspicious"
        assert result.guardrail_candidate is True


# ------------------------------------------------------------------
# build_classification_prompt
# ------------------------------------------------------------------


class TestBuildClassificationPrompt:
    def test_includes_json_instruction(self):
        prompt = build_classification_prompt(
            flow_text="<pck>00112233",
            five_tuple={"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "src_port": 1234, "dst_port": 445, "protocol": "TCP"},
        )
        assert "JSON" in prompt
        assert "label" in prompt

    def test_includes_five_tuple(self):
        prompt = build_classification_prompt(
            flow_text="<pck>00112233",
            five_tuple={"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "src_port": 1234, "dst_port": 445, "protocol": "TCP"},
        )
        assert "445" in prompt
        assert "10.0.0.1" in prompt

    def test_includes_flow_text(self):
        prompt = build_classification_prompt(
            flow_text="<pck>deadbeef",
            five_tuple={"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "src_port": 1234, "dst_port": 80, "protocol": "TCP"},
        )
        assert "deadbeef" in prompt

    def test_mentions_allowed_labels(self):
        prompt = build_classification_prompt(
            flow_text="test",
            five_tuple={"src_ip": "a", "dst_ip": "b", "src_port": 1, "dst_port": 2, "protocol": "TCP"},
        )
        for label in ALLOWED_LABELS:
            assert label in prompt

    def test_uses_neutral_normal_guidance(self):
        prompt = build_classification_prompt(
            flow_text="test",
            five_tuple={"src_ip": "a", "dst_ip": "b", "src_port": 1, "dst_port": 2, "protocol": "TCP"},
        )

        # The prompt must NOT bias toward Suspicious; it should describe when
        # Normal is appropriate, so benign traffic can be correctly labelled.
        assert 'prefer "Suspicious"' not in prompt
        assert "Normal" in prompt
        assert "benign" in prompt.lower()

    def test_includes_few_shot_examples(self):
        prompt = build_classification_prompt(
            flow_text="test",
            five_tuple={"src_ip": "a", "dst_ip": "b", "src_port": 1, "dst_port": 2, "protocol": "TCP"},
        )

        # Few-shot examples anchor the small model's output format and label
        # behaviour. A benign example (Normal) and a malicious example must
        # both be present.
        assert "Normal" in prompt
        assert "Malware" in prompt

    def test_constrains_rationale_length(self):
        prompt = build_classification_prompt(
            flow_text="test",
            five_tuple={"src_ip": "a", "dst_ip": "b", "src_port": 1, "dst_port": 2, "protocol": "TCP"},
        )

        # Keeps the model concise so output fits a 256-token budget without
        # truncation, and reduces parse failures.
        assert "rationale" in prompt.lower()
        assert "40 words" in prompt

    def test_requires_evidence_signals_in_output_schema(self):
        prompt = build_classification_prompt(
            flow_text="test",
            five_tuple={"src_ip": "a", "dst_ip": "b", "src_port": 1, "dst_port": 2, "protocol": "TCP"},
        )

        assert '"evidence_signals"' in prompt
        assert "JSON array" in prompt


# ------------------------------------------------------------------
# ClassificationParseResult dataclass
# ------------------------------------------------------------------


class TestClassificationParseResult:
    def test_default_values(self):
        result = ClassificationParseResult(label="Normal", confidence=0.9, rationale="test")
        assert result.evidence_signals == []
        assert result.parse_status == "ok"
        assert result.raw_response == ""
        assert result.guardrail_candidate is False

    def test_stores_all_fields(self):
        result = ClassificationParseResult(
            label="Exploit",
            confidence=0.88,
            rationale="SMB exploit",
            evidence_signals=["dst_port_445"],
            parse_status="ok",
            raw_response='{"label":"Exploit"}',
            guardrail_candidate=False,
        )
        assert result.label == "Exploit"
        assert result.confidence == 0.88
        assert result.rationale == "SMB exploit"
        assert result.evidence_signals == ["dst_port_445"]
        assert result.parse_status == "ok"
        assert result.raw_response == '{"label":"Exploit"}'
        assert result.guardrail_candidate is False
