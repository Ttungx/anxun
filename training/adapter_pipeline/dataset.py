from __future__ import annotations

import json
import hashlib
from pathlib import Path
import re
from typing import Any, Iterator, Mapping


class UnmappedLabelError(ValueError):
    """Raised when a raw label has no explicit contract mapping."""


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


def iter_records(path: Path) -> Iterator[dict[str, Any]]:
    """Stream JSONL; fall back to array mode only for actual JSON arrays."""
    with path.open("r", encoding="utf-8") as handle:
        first = ""
        for line in handle:
            if line.strip():
                first = line.strip()
                break
    if not first:
        return
    if first.startswith("{"):
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)
        return
    yield from load_records(path)


def normalize_raw_label(raw_label: str) -> str:
    return " ".join(str(raw_label).strip().split())


def should_exclude_raw_label(dataset_name: str, raw_label: str, plan: dict[str, Any]) -> bool:
    dataset = plan["datasets"][dataset_name]
    excluded = {normalize_raw_label(item) for item in dataset.get("exclude_raw_labels", [])}
    return normalize_raw_label(raw_label) in excluded


def map_label(dataset_name: str, raw_label: str, plan: dict[str, Any]) -> str:
    dataset = plan["datasets"][dataset_name]
    normalized = normalize_raw_label(raw_label)
    label_map = {
        normalize_raw_label(source): target
        for source, target in dataset.get("label_map", {}).items()
    }
    if normalized in label_map:
        return label_map[normalized]
    if dataset.get("map_all_labels_to"):
        return dataset["map_all_labels_to"]
    if dataset.get("default_label"):
        return dataset["default_label"]
    raise UnmappedLabelError(f"Unmapped label for {dataset_name}: {raw_label!r}")


_PACKET_FIELD_PATTERN = re.compile(r"([a-z0-9_.]+)\s*:\s*([^,|]+)", flags=re.IGNORECASE)
def sanitize_flow_text(flow_text: str) -> str:
    """Project tshark packet fields onto Edge runtime's five-field flow text."""
    fields = {
        match.group(1).lower(): match.group(2).strip()
        for match in _PACKET_FIELD_PATTERN.finditer(flow_text)
    }
    protocol = fields.get("ip.proto", "")
    if protocol == "6" or any(key.startswith("tcp.") for key in fields):
        protocol = "TCP"
    elif protocol == "17" or any(key.startswith("udp.") for key in fields):
        protocol = "UDP"
    src_port = fields.get("tcp.srcport") or fields.get("udp.srcport")
    dst_port = fields.get("tcp.dstport") or fields.get("udp.dstport")
    runtime_fields = [
        ("ip.len", fields.get("ip.len")),
        ("ip.proto", protocol or None),
        ("tcp.srcport", src_port),
        ("tcp.dstport", dst_port),
        ("flags", fields.get("tcp.flags") or fields.get("flags") or ""),
    ]
    return ", ".join(f"{key}: {value}" for key, value in runtime_fields if value is not None)


def training_group_fingerprint(dataset_name: str, record: Mapping[str, Any]) -> str:
    """Build a capture-aware flow proxy when upstream omitted capture/flow IDs."""
    five_tuple = record.get("five_tuple")
    flow_text = str(record.get("flow_text", ""))
    grouping_source = str(record.get("instruction", "")) or flow_text
    fields = {
        match.group(1).lower(): match.group(2).strip()
        for match in _PACKET_FIELD_PATTERN.finditer(grouping_source)
    }
    epoch_text = fields.get("frame.time_epoch")
    try:
        hour_bucket = int(float(epoch_text)) // 3600 if epoch_text else None
    except ValueError:
        hour_bucket = None
    stream_id = fields.get("tcp.stream") or fields.get("udp.stream")
    if isinstance(five_tuple, Mapping) and five_tuple and hour_bucket is not None:
        identity: object = {
            "dataset": dataset_name,
            "hour_bucket": hour_bucket,
            "stream_id": stream_id,
            "five_tuple": dict(five_tuple),
        }
    else:
        identity = {
            "dataset": dataset_name,
            "flow_text": flow_text,
            "instruction": str(record.get("instruction", "")).strip() if not flow_text else "",
            "input": str(record.get("input", "")).strip() if not flow_text else "",
        }
    canonical = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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

    flow_text = sanitize_flow_text(packet_text.strip())
    if not flow_text:
        return None

    fields = {
        match.group(1).lower(): match.group(2).strip()
        for match in _PACKET_FIELD_PATTERN.finditer(packet_text)
    }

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
        "confidence": None,
        "rationale": "",
        "evidence_signals": [],
    }
    record: dict[str, Any] = {
        "instruction": instruction,
        "input": str(raw_record.get("input", "")).strip(),
        "output": json.dumps(output, ensure_ascii=False),
    }
    runtime_metadata = extract_runtime_metadata(raw_record)
    if runtime_metadata:
        runtime_metadata["flow_text"] = sanitize_flow_text(str(runtime_metadata["flow_text"]))
        record.update(runtime_metadata)
    from training.adapter_pipeline.serializer import build_training_messages

    record["messages"] = build_training_messages(record)
    return record
