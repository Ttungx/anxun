from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Mapping


def load_plan(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] == "[":
        payload = json.loads(text)
        return payload if isinstance(payload, list) else [payload]
    if text[0] == "{":
        try:
            payload = json.loads(text)
            return payload if isinstance(payload, list) else [payload]
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
    raise ValueError(f"Unsupported dataset format: {path}")


def map_label(dataset_name: str, raw_label: str, plan: dict[str, Any]) -> str:
    dataset = plan["datasets"][dataset_name]
    if "label_map" in dataset and raw_label in dataset["label_map"]:
        return dataset["label_map"][raw_label]
    if dataset.get("map_all_labels_to"):
        return dataset["map_all_labels_to"]
    return dataset.get("default_label", "Suspicious")


_PACKET_FIELD_PATTERN = re.compile(r"([a-z0-9_.]+)\s*:\s*([^,|]+)", flags=re.IGNORECASE)


def _parse_port(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def _derive_protocol(fields: dict[str, str]) -> str | None:
    if "tcp.srcport" in fields or "tcp.dstport" in fields:
        return "TCP"
    if "udp.srcport" in fields or "udp.dstport" in fields:
        return "UDP"

    ip_proto = fields.get("ip.proto", "").strip().upper()
    if ip_proto in {"6", "TCP"}:
        return "TCP"
    if ip_proto in {"17", "UDP"}:
        return "UDP"
    return None


def _extract_runtime_metadata_from_instruction(instruction: str) -> dict[str, Any] | None:
    marker, separator, packet_text = instruction.partition("<packet>:")
    if not separator:
        return None

    flow_text = packet_text.strip()
    if not flow_text:
        return None

    fields = {match.group(1).lower(): match.group(2).strip() for match in _PACKET_FIELD_PATTERN.finditer(flow_text)}

    src_ip = fields.get("ip.src")
    dst_ip = fields.get("ip.dst")
    protocol = _derive_protocol(fields)

    src_port = _parse_port(fields.get("tcp.srcport") or fields.get("udp.srcport"))
    dst_port = _parse_port(fields.get("tcp.dstport") or fields.get("udp.dstport"))

    if not all([src_ip, dst_ip, protocol, src_port is not None, dst_port is not None]):
        return None

    five_tuple = {
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "src_port": src_port,
        "dst_port": dst_port,
        "protocol": protocol,
    }
    return {
        "flow_text": flow_text,
        "five_tuple": five_tuple,
        "flow": {
            "five_tuple": five_tuple,
            "flow_metadata": {"packet_count": 1},
        },
    }


def extract_runtime_metadata(record: Mapping[str, Any]) -> dict[str, Any] | None:
    runtime_metadata: dict[str, Any] = {}

    flow_text = record.get("flow_text")
    five_tuple = record.get("five_tuple")
    if isinstance(flow_text, str) and isinstance(five_tuple, dict):
        runtime_metadata.update(
            {
            "flow_text": flow_text,
            "five_tuple": five_tuple,
            }
        )
        flow = record.get("flow")
        if isinstance(flow, dict):
            runtime_metadata["flow"] = flow

    guardrail_flow = record.get("guardrail_flow")
    if isinstance(guardrail_flow, dict):
        runtime_metadata["guardrail_flow"] = guardrail_flow

    svm_confidence = record.get("svm_confidence")
    if svm_confidence is not None:
        runtime_metadata["svm_confidence"] = svm_confidence

    if runtime_metadata:
        return runtime_metadata

    instruction = str(record.get("instruction", "")).strip()
    derived_metadata = _extract_runtime_metadata_from_instruction(instruction)
    if derived_metadata is None:
        return None
    return derived_metadata


def build_training_record(dataset_name: str, raw_record: dict[str, Any], mapped_label: str) -> dict[str, Any]:
    instruction = str(raw_record["instruction"]).strip()
    output = {
        "label": mapped_label,
        "confidence": 0.9 if mapped_label != "Suspicious" else 0.6,
        "rationale": f"{dataset_name} mapped to {mapped_label}",
        "evidence_signals": [f"source_dataset={dataset_name}"],
    }
    record: dict[str, Any] = {
        "instruction": instruction,
        "input": str(raw_record.get("input", "")).strip(),
        "output": json.dumps(output, ensure_ascii=False),
    }
    runtime_metadata = extract_runtime_metadata(raw_record)
    if runtime_metadata:
        record.update(runtime_metadata)
    return record
