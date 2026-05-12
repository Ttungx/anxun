from app.llm_client import ExternalLLMClient


def test_parse_content_accepts_fenced_json_object():
    client = ExternalLLMClient()

    parsed = client._parse_content(
        '```json\n'
        '{"summary":"network risk is high","findings":["dns"],'
        '"recommended_actions":["isolate host"],"confidence_notes":"structured"}'
        '\n```'
    )

    assert parsed == {
        "summary": "network risk is high",
        "findings": ["dns"],
        "recommended_actions": ["isolate host"],
        "confidence_notes": "structured",
    }
