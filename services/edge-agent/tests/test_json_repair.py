"""Tests for the LLM output JSON repair / extraction utility.

These exercise the multi-layer tolerance strategy used to recover a valid
JSON object from small-LLM (qwen3.5-0.8b) outputs that are frequently
truncated by a tight ``max_tokens`` budget, wrapped in markdown fences, or
surrounded by prose.
"""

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

import json

from app.json_repair import extract_json_object


class TestExtractJsonObjectHappyPath:
    def test_returns_clean_json_unchanged(self):
        text = '{"label": "Normal", "confidence": 0.9}'
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result) == {"label": "Normal", "confidence": 0.9}

    def test_strips_surrounding_whitespace(self):
        text = '   \n {"label": "Scan"} \n  '
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "Scan"


class TestExtractJsonObjectFenced:
    def test_strips_markdown_json_fence(self):
        text = '```json\n{"label": "Normal"}\n```'
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "Normal"

    def test_strips_bare_markdown_fence(self):
        text = '```\n{"label": "Malware"}\n```'
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "Malware"


class TestExtractJsonObjectProseWrapped:
    def test_extracts_json_from_leading_prose(self):
        text = 'Here is the classification result:\n{"label": "C2", "confidence": 0.8}'
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "C2"

    def test_extracts_json_with_trailing_prose(self):
        text = '{"label": "DDoS"}\n\nLet me know if you need more details.'
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "DDoS"

    def test_extracts_json_surrounded_by_prose(self):
        text = (
            'Sure, here is the JSON output you requested.\n'
            '{"label": "Scan", "confidence": 0.7, "rationale": "port sweep"}\n'
            'That covers the analysis.'
        )
        result = extract_json_object(text)
        assert result is not None
        assert json.loads(result)["label"] == "Scan"


class TestExtractJsonObjectTruncated:
    def test_repairs_truncated_object_missing_closing_brace(self):
        # cut right after a complete value, missing the final '}'
        text = '{"label": "Suspicious", "confidence": 0.95'
        result = extract_json_object(text)
        assert result is not None
        parsed = json.loads(result)
        assert parsed["label"] == "Suspicious"
        assert parsed["confidence"] == 0.95

    def test_repairs_truncated_string_value(self):
        # rationale truncated mid-string, evidence_signals never started.
        # The incomplete key/value pair may be dropped; the key requirement
        # is that earlier complete values (label, confidence) survive.
        text = '{"label": "Scan", "confidence": 0.4, "rationale": "por'
        result = extract_json_object(text)
        assert result is not None
        parsed = json.loads(result)
        assert parsed["label"] == "Scan"
        assert parsed["confidence"] == 0.4

    def test_repairs_truncated_array_value(self):
        # evidence_signals array truncated mid-element
        text = '{"label": "Malware", "evidence_signals": ["beacon", "dns'
        result = extract_json_object(text)
        assert result is not None
        parsed = json.loads(result)
        assert parsed["label"] == "Malware"

    def test_repairs_truncated_after_array_comma(self):
        text = '{"label": "C2", "evidence_signals": ["a", "b",'
        result = extract_json_object(text)
        assert result is not None
        parsed = json.loads(result)
        assert parsed["label"] == "C2"

    def test_repairs_truncated_inside_nested_string_with_quotes(self):
        # rationale contains escaped quote then truncates
        text = '{"label": "Exploit", "rationale": "uses \\"classic\\" overfl'
        result = extract_json_object(text)
        assert result is not None
        parsed = json.loads(result)
        assert parsed["label"] == "Exploit"


class TestExtractJsonObjectFailure:
    def test_returns_none_for_pure_prose(self):
        assert extract_json_object("Classification: not normal") is None

    def test_returns_none_for_empty_string(self):
        assert extract_json_object("") is None
        assert extract_json_object("   \n  ") is None

    def test_returns_none_for_no_brace(self):
        assert extract_json_object("just some words without braces") is None
