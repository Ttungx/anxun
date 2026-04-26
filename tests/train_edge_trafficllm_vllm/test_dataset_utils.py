from pathlib import Path
import json
import sys

import pytest


WORKSPACE = Path("model/train/edge_trafficllm_vllm").resolve()
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from dataset_utils import build_training_record, load_plan, map_label, load_records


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
    plan = load_plan(Path("model/train/edge_trafficllm_vllm/configs/dataset_plan.json"))
    assert map_label("ustc-tfc-2016", "Geodo", plan) == "Malware"
    assert map_label("iscx-botnet-2014", "RBot", plan) == "C2"
    assert map_label("csic-2010", "malicious", plan) == "Exploit"
    assert map_label("dapt-2020", "APT", plan) == "C2"


def test_map_label_falls_back_to_default_label_or_suspicious():
    assert map_label("demo", "unknown", {"datasets": {"demo": {"default_label": "Scan"}}}) == "Scan"
    assert map_label("demo", "unknown", {"datasets": {"demo": {}}}) == "Suspicious"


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
    assert payload["confidence"] == 0.9
    assert payload["rationale"] == "ustc-tfc-2016 mapped to Malware"
    assert payload["evidence_signals"] == ["source_dataset=ustc-tfc-2016"]
