import json
from pathlib import Path

import pytest

from training.adapter_pipeline.dataset import (
    UnmappedLabelError,
    build_training_record,
    extract_runtime_metadata,
    load_plan,
    load_records,
    map_label,
    sanitize_flow_text,
    should_exclude_raw_label,
)


def test_load_records_supports_jsonl(tmp_path):
    source = tmp_path / "records.json"
    source.write_text('{"instruction":"a","output":"Geodo"}\n{"instruction":"b","output":"normal"}\n', encoding="utf-8")
    records = load_records(source)
    assert len(records) == 2
    assert records[0]["output"] == "Geodo"


def test_load_records_returns_empty_list_for_empty_file(tmp_path):
    source = tmp_path / "empty.jsonl"
    source.write_text("\n", encoding="utf-8")
    assert load_records(source) == []


def test_load_records_raises_for_malformed_jsonl_line(tmp_path):
    source = tmp_path / "broken.jsonl"
    source.write_text('{"instruction":"a"}\nnot-json\n', encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_records(source)


def test_map_core_detection_labels_to_contract():
    plan = load_plan(Path("training/adapter_pipeline/configs/trafficllm_sources.json"))
    assert map_label("ustc-tfc-2016", "Geodo", plan) == "Malware"
    assert map_label("iscx-botnet-2014", "RBot", plan) == "C2"
    assert map_label("csic-2010", "malicious", plan) == "Exploit"
    assert map_label("dapt-2020", "APT", plan) == "C2"


def test_map_label_requires_an_explicit_mapping_or_default():
    assert map_label("demo", "unknown", {"datasets": {"demo": {"default_label": "Scan"}}}) == "Scan"
    with pytest.raises(UnmappedLabelError, match="Unmapped label"):
        map_label("demo", "unknown", {"datasets": {"demo": {}}})


def test_map_label_normalizes_whitespace_and_handles_doh_sentences():
    plan = load_plan(Path("training/adapter_pipeline/configs/trafficllm_sources.json"))
    assert map_label(
        "dohbrw-2020",
        "  The traffic category is likely to be recognized as benign.  ",
        plan,
    ) == "Normal"


def test_conflicting_cross_dataset_labels_are_excluded():
    plan = load_plan(Path("training/adapter_pipeline/configs/trafficllm_sources.json"))
    assert should_exclude_raw_label("ustc-tfc-2016", "Virut", plan)
    assert should_exclude_raw_label("iscx-botnet-2014", "Neris", plan)


def test_sanitize_flow_text_removes_raw_payload_and_mac_addresses():
    text = (
        "eth.src: aa:bb:cc:dd:ee:ff, ip.src: 10.0.0.1, tcp.dstport: 443, "
        "tcp.payload: 001122, data.data: deadbeef"
    )
    assert sanitize_flow_text(text) == "ip.proto: TCP, tcp.dstport: 443, flags: "


def test_build_training_record_emits_valid_contract_json():
    record = build_training_record(
        dataset_name="ustc-tfc-2016",
        raw_record={"instruction": "Inspect flow", "input": "dst_port=445", "output": "Geodo"},
        mapped_label="Malware",
    )
    payload = json.loads(record["output"])
    assert record["instruction"] == "Inspect flow"
    assert record["input"] == "dst_port=445"
    assert payload["label"] == "Malware"
    assert payload["confidence"] is None
    assert payload["rationale"] == ""
    assert payload["evidence_signals"] == []
    assert [message["role"] for message in record["messages"]] == ["system", "user", "assistant"]
    assert record["messages"][-1]["content"] == record["output"]


def test_build_training_record_adds_runtime_metadata_for_packet_style_instruction():
    instruction = (
        "Classify packet trace\n"
        "<packet>: ip.src: 10.0.0.1, ip.dst: 10.0.0.2, tcp.srcport: 12345, tcp.dstport: 445"
    )
    record = build_training_record(
        dataset_name="ustc-tfc-2016",
        raw_record={"instruction": instruction, "output": "Geodo"},
        mapped_label="Malware",
    )

    assert record["flow_text"] == "ip.proto: TCP, tcp.srcport: 12345, tcp.dstport: 445, flags: "
    assert record["five_tuple"] == {
        "src_ip": "10.0.0.1",
        "dst_ip": "10.0.0.2",
        "src_port": 12345,
        "dst_port": 445,
        "protocol": "TCP",
    }
    assert record["flow"] == {
        "five_tuple": record["five_tuple"],
        "flow_metadata": {"packet_count": 1},
    }
    assert "Five-tuple:" in record["messages"][1]["content"]
    assert "Flow text:" in record["messages"][1]["content"]


def test_build_training_record_skips_runtime_metadata_for_non_packet_instruction():
    record = build_training_record(
        dataset_name="csic-2010",
        raw_record={
            "instruction": "Classify the HTTP request",
            "input": "GET /tienda1/publico/anadir.jsp?id=2 HTTP/1.1",
            "output": "malicious",
        },
        mapped_label="Exploit",
    )

    assert "flow_text" not in record
    assert "five_tuple" not in record
    assert "flow" not in record


def test_extract_runtime_metadata_preserves_existing_metadata_without_derivation():
    guardrail_flow = {
        "five_tuple": {"dst_port": 445},
        "flow_metadata": {"packet_count": 3},
    }
    record = {
        "instruction": "ignore me",
        "flow_text": "<pck>cafebabe",
        "five_tuple": {
            "src_ip": "10.0.0.1",
            "dst_ip": "10.0.0.2",
            "src_port": 12345,
            "dst_port": 445,
            "protocol": "TCP",
        },
        "guardrail_flow": guardrail_flow,
        "svm_confidence": 0.92,
    }

    assert extract_runtime_metadata(record) == {
        "flow_text": "<pck>cafebabe",
        "five_tuple": {
            "src_ip": "10.0.0.1",
            "dst_ip": "10.0.0.2",
            "src_port": 12345,
            "dst_port": 445,
            "protocol": "TCP",
        },
        "guardrail_flow": guardrail_flow,
        "svm_confidence": 0.92,
    }
