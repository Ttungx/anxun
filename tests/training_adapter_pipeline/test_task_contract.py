import pytest

from training.adapter_pipeline.task_contract import (
    build_task_messages,
    parse_task_prediction,
    validate_task_target,
)


def test_task_messages_do_not_train_verdict_or_signal_fields() -> None:
    row = {
        "llm_view": "<flow view=tanwei.llm-render/v1 proto=TCP packets=1 bytes=74></flow>",
        "allowed_labels": ["Cridex", "Gmail"],
        "target": {
            "task_id": "encrypted-malware-traffic/v1",
            "raw_label": "Cridex",
            "abstain": False,
        },
    }

    messages = build_task_messages(row)

    assert messages[-1]["content"] == (
        '{"abstain":false,"raw_label":"Cridex","task_id":"encrypted-malware-traffic/v1"}'
    )
    assert "verdict" not in messages[-1]["content"]
    assert "signals" not in messages[-1]["content"]
    assert "confidence" not in messages[-1]["content"]
    assert "Allowed raw_label values: Cridex, Gmail" in messages[1]["content"]


def test_task_target_requires_exact_schema_and_ontology() -> None:
    allowed = frozenset({"Cridex"})
    validate_task_target(
        {"task_id": "encrypted-malware-traffic/v1", "raw_label": "Cridex", "abstain": False},
        task_id="encrypted-malware-traffic/v1",
        allowed_labels=allowed,
    )

    with pytest.raises(ValueError, match="only"):
        validate_task_target(
            {
                "task_id": "encrypted-malware-traffic/v1",
                "raw_label": "Cridex",
                "abstain": False,
                "confidence": 0.9,
            },
            task_id="encrypted-malware-traffic/v1",
            allowed_labels=allowed,
        )


def test_task_prediction_parser_accepts_exact_json_and_rejects_extra_semantics() -> None:
    allowed = frozenset({"Cridex"})
    assert parse_task_prediction(
        '{"task_id":"encrypted-malware-traffic/v1","raw_label":"Cridex","abstain":false}',
        task_id="encrypted-malware-traffic/v1",
        allowed_labels=allowed,
    )["raw_label"] == "Cridex"

    with pytest.raises(ValueError, match="only"):
        parse_task_prediction(
            '{"task_id":"encrypted-malware-traffic/v1","raw_label":"Cridex",'
            '"abstain":false,"verdict":"malicious"}',
            task_id="encrypted-malware-traffic/v1",
            allowed_labels=allowed,
        )
