from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Iterable, Iterator, Mapping

from tanwei_traffic import (
    FlowHeaderV2,
    FlowObservationV2,
    PacketObservationV2,
    build_bidirectional_flow_identity,
    render_llm_view,
    render_view_sha256,
    validate_observation,
)

from training.adapter_pipeline.dataset import iter_records
from training.adapter_pipeline.task_contract import build_task_messages


PACKET_MARKER = "<packet>:"
FIELD_PATTERN = re.compile(r"([a-z0-9_.]+)\s*:\s*([^,|]+)", flags=re.IGNORECASE)


class UstcMaterializationError(ValueError):
    """Raised when USTC packet rows cannot support the declared proxy flow."""


@dataclass(frozen=True, slots=True)
class ParsedUstcPacket:
    source_label: str
    frame_number: int | None
    epoch_seconds: float
    frame_length: int | None
    ip_length: int | None
    protocol: str
    src_address: str
    dst_address: str
    src_port: int
    dst_port: int
    stream_id: str | None
    transport_payload_length: int | None
    tcp_flags: str | None
    tcp_window: int | None
    transport_header_length: int | None
    udp_length: int | None
    missing_fields: tuple[str, ...]

    @property
    def hour_bucket(self) -> int:
        return int(self.epoch_seconds) // 3600

    @property
    def endpoint_pair(self) -> tuple[tuple[str, int], tuple[str, int]]:
        return tuple(sorted(((self.src_address, self.src_port), (self.dst_address, self.dst_port))))  # type: ignore[return-value]

    @property
    def proxy_group_key(self) -> tuple[object, ...]:
        return (self.hour_bucket, self.stream_id, self.protocol, self.endpoint_pair)


def _parse_int(value: str | None, *, base: int = 10) -> int | None:
    if value is None:
        return None
    try:
        return int(value.strip(), base)
    except ValueError:
        return None


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value.strip())
    except ValueError:
        return None


def _protocol(fields: Mapping[str, str]) -> str | None:
    if "tcp.srcport" in fields or "tcp.dstport" in fields:
        return "TCP"
    if "udp.srcport" in fields or "udp.dstport" in fields:
        return "UDP"
    value = fields.get("ip.proto", "").strip().upper()
    return {"6": "TCP", "17": "UDP", "TCP": "TCP", "UDP": "UDP"}.get(value)


def parse_ustc_packet(
    record: Mapping[str, Any],
    *,
    allowed_labels: frozenset[str],
    label_aliases: Mapping[str, str] | None = None,
) -> ParsedUstcPacket | None:
    raw_label = str(record.get("output", "")).strip()
    label = str((label_aliases or {}).get(raw_label, raw_label))
    if label not in allowed_labels:
        raise UstcMaterializationError(f"USTC row has label outside the frozen ontology: {label!r}")
    instruction = str(record.get("instruction", ""))
    _, separator, packet_text = instruction.partition(PACKET_MARKER)
    if not separator:
        return None
    fields = {
        match.group(1).lower(): match.group(2).strip()
        for match in FIELD_PATTERN.finditer(packet_text)
    }
    protocol = _protocol(fields)
    src_address = fields.get("ip.src")
    dst_address = fields.get("ip.dst")
    src_port = _parse_int(fields.get("tcp.srcport") or fields.get("udp.srcport"))
    dst_port = _parse_int(fields.get("tcp.dstport") or fields.get("udp.dstport"))
    epoch_seconds = _parse_float(fields.get("frame.time_epoch"))
    if None in (protocol, src_address, dst_address, src_port, dst_port, epoch_seconds):
        return None

    frame_length = _parse_int(fields.get("frame.len"))
    ip_length = _parse_int(fields.get("ip.len"))
    transport_payload_length = _parse_int(fields.get("tcp.len"))
    if protocol == "UDP":
        udp_length = _parse_int(fields.get("udp.length") or fields.get("udp.length_raw"))
        transport_payload_length = max(0, udp_length - 8) if udp_length is not None else None
    else:
        udp_length = None
    tcp_flags_raw = fields.get("tcp.flags") if protocol == "TCP" else None
    tcp_flags_value = _parse_int(tcp_flags_raw, base=16) if tcp_flags_raw else None
    tcp_flags = _tcp_flags_text(tcp_flags_value) if tcp_flags_value is not None else None
    tcp_window = _parse_int(fields.get("tcp.window_size")) if protocol == "TCP" else None
    transport_header_length = _parse_int(fields.get("tcp.hdr_len")) if protocol == "TCP" else None
    missing_fields = tuple(
        name
        for name, value in (
            ("frame_length", frame_length),
            ("ip_length", ip_length),
            ("transport_payload_length", transport_payload_length),
            ("tcp_flags", tcp_flags if protocol == "TCP" else "not_applicable"),
            ("tcp_window", tcp_window if protocol == "TCP" else 0),
            ("transport_header_length", transport_header_length if protocol == "TCP" else 0),
            ("udp_length", udp_length if protocol == "UDP" else 0),
        )
        if value is None
    )
    return ParsedUstcPacket(
        source_label=label,
        frame_number=_parse_int(fields.get("frame.number")),
        epoch_seconds=float(epoch_seconds),
        frame_length=frame_length,
        ip_length=ip_length,
        protocol=str(protocol),
        src_address=str(src_address),
        dst_address=str(dst_address),
        src_port=int(src_port),
        dst_port=int(dst_port),
        stream_id=fields.get("tcp.stream") or fields.get("udp.stream"),
        transport_payload_length=transport_payload_length,
        tcp_flags=tcp_flags,
        tcp_window=tcp_window,
        transport_header_length=transport_header_length,
        udp_length=udp_length,
        missing_fields=missing_fields,
    )


def _tcp_flags_text(value: int) -> str:
    names = ((0x02, "S"), (0x10, "A"), (0x08, "P"), (0x01, "F"), (0x04, "R"), (0x20, "U"))
    return "".join(name for mask, name in names if value & mask) or "-"


def iter_ustc_packets(
    paths: Iterable[Path],
    *,
    allowed_labels: frozenset[str],
    label_aliases: Mapping[str, str] | None = None,
    max_source_rows: int = -1,
    audit_stats: dict[str, int] | None = None,
) -> Iterator[ParsedUstcPacket]:
    scanned = 0
    parsed_rows = 0
    unparseable_rows = 0
    for path in paths:
        for record in iter_records(path):
            if max_source_rows >= 0 and scanned >= max_source_rows:
                if audit_stats is not None:
                    audit_stats.update(
                        {
                            "source_rows_scanned": scanned,
                            "parsed_packet_rows": parsed_rows,
                            "unparseable_packet_rows": unparseable_rows,
                        }
                    )
                return
            scanned += 1
            parsed = parse_ustc_packet(
                record,
                allowed_labels=allowed_labels,
                label_aliases=label_aliases,
            )
            if parsed is not None:
                parsed_rows += 1
                yield parsed
            else:
                unparseable_rows += 1
    if audit_stats is not None:
        audit_stats.update(
            {
                "source_rows_scanned": scanned,
                "parsed_packet_rows": parsed_rows,
                "unparseable_packet_rows": unparseable_rows,
            }
        )


def _proxy_capture_identity(packet: ParsedUstcPacket, *, source_dataset: str) -> str:
    canonical = json.dumps(
        {
            "dataset": source_dataset,
            "hour_bucket": packet.hour_bucket,
            "stream_id": packet.stream_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def aggregate_ustc_flows(
    packets: Iterable[ParsedUstcPacket],
    *,
    task_id: str,
    source_dataset: str,
    label_provenance: str,
    max_packets_per_flow: int,
) -> tuple[list[FlowObservationV2], dict[str, int]]:
    grouped: defaultdict[tuple[object, ...], list[ParsedUstcPacket]] = defaultdict(list)
    scanned_packets = 0
    for packet in packets:
        grouped[packet.proxy_group_key].append(packet)
        scanned_packets += 1

    observations: list[FlowObservationV2] = []
    conflicting_groups = 0
    for group_key in sorted(grouped, key=repr):
        flow_packets = grouped[group_key]
        labels = {packet.source_label for packet in flow_packets}
        if len(labels) != 1:
            conflicting_groups += 1
            continue
        flow_packets.sort(
            key=lambda packet: (
                packet.epoch_seconds,
                packet.frame_number if packet.frame_number is not None else 2**63,
                packet.src_address,
                packet.src_port,
            )
        )
        first = flow_packets[0]
        originator = (first.src_address, first.src_port)
        capture_identity = _proxy_capture_identity(first, source_dataset=source_dataset)
        flow_identity = build_bidirectional_flow_identity(
            source_dataset=source_dataset,
            capture_identity=capture_identity,
            l4_protocol=first.protocol,
            endpoint_a_address=first.src_address,
            endpoint_a_port=first.src_port,
            endpoint_b_address=first.dst_address,
            endpoint_b_port=first.dst_port,
            transport_stream_id=first.stream_id,
        )
        retained = flow_packets[:max_packets_per_flow]
        packet_observations = []
        previous_epoch = None
        for index, packet in enumerate(retained):
            delta_us = 0 if previous_epoch is None else max(0, round((packet.epoch_seconds - previous_epoch) * 1_000_000))
            previous_epoch = packet.epoch_seconds
            packet_observations.append(
                PacketObservationV2(
                    index=index,
                    direction="o2r" if (packet.src_address, packet.src_port) == originator else "r2o",
                    frame_length=packet.frame_length,
                    ip_length=packet.ip_length,
                    transport_payload_length=packet.transport_payload_length,
                    delta_us=delta_us,
                    tcp_flags=packet.tcp_flags,
                    tcp_window=packet.tcp_window,
                    transport_header_length=packet.transport_header_length,
                    udp_length=packet.udp_length,
                    missing_fields=packet.missing_fields,
                )
            )
        truncated = len(flow_packets) > len(retained)
        duration_us = max(0, round((retained[-1].epoch_seconds - retained[0].epoch_seconds) * 1_000_000))
        observation = FlowObservationV2(
            sample_id=hashlib.sha256(f"{task_id}:{flow_identity}".encode("utf-8")).hexdigest(),
            task_id=task_id,
            source_dataset=source_dataset,
            source_label=first.source_label,
            label_provenance=label_provenance,
            capture_identity_kind="proxy",
            capture_identity=capture_identity,
            flow_identity=flow_identity,
            flow_header=FlowHeaderV2(
                l4_protocol=first.protocol,
                originator_role="first_observed",
                packet_count=len(packet_observations),
                total_bytes=sum(packet.frame_length or 0 for packet in retained),
                duration_us=duration_us,
                truncated=truncated,
                truncation_reason="max_packets_per_flow" if truncated else None,
            ),
            packets=tuple(packet_observations),
        )
        validate_observation(observation)
        observations.append(observation)

    if conflicting_groups:
        raise UstcMaterializationError(
            f"Found {conflicting_groups} proxy flow groups with conflicting labels; "
            "capture identity is insufficient for safe materialization"
        )
    return observations, {
        "scanned_packets": scanned_packets,
        "proxy_flow_groups": len(grouped),
        "materialized_flows": len(observations),
        "conflicting_groups": conflicting_groups,
    }


def deterministic_split(flow_identity: str, *, seed: int, train_ratio: float, validation_ratio: float) -> str:
    value = int(hashlib.sha256(f"{seed}:{flow_identity}".encode("utf-8")).hexdigest()[:16], 16) / 2**64
    if value < train_ratio:
        return "train"
    if value < train_ratio + validation_ratio:
        return "validation"
    return "test"


def build_e0_rows(
    observations: Iterable[FlowObservationV2],
    *,
    allowed_labels: tuple[str, ...],
    seed: int,
    train_ratio: float,
    validation_ratio: float,
    max_flows_per_label_per_split: int,
) -> dict[str, list[dict[str, Any]]]:
    buckets: defaultdict[tuple[str, str], list[FlowObservationV2]] = defaultdict(list)
    for observation in observations:
        split = deterministic_split(
            observation.flow_identity,
            seed=seed,
            train_ratio=train_ratio,
            validation_ratio=validation_ratio,
        )
        buckets[(split, observation.source_label)].append(observation)

    rows: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}
    for (split, label), values in sorted(buckets.items()):
        values.sort(key=lambda observation: hashlib.sha256(f"{seed}:{observation.sample_id}".encode()).hexdigest())
        selected = (
            values
            if max_flows_per_label_per_split < 0
            else values[:max_flows_per_label_per_split]
        )
        for observation in selected:
            target = {"task_id": observation.task_id, "raw_label": label, "abstain": False}
            row = {
                    "sample_id": observation.sample_id,
                    "group_id": observation.flow_identity,
                    "source_dataset": observation.source_dataset,
                    "source_label": label,
                    "label_provenance": observation.label_provenance,
                    "observation": asdict(observation),
                    "llm_view": render_llm_view(observation),
                    "llm_view_sha256": render_view_sha256(observation),
                    "target": target,
                    "allowed_labels": list(allowed_labels),
                }
            row["messages"] = build_task_messages(row)
            rows[split].append(row)
    for split in rows:
        rows[split].sort(key=lambda row: str(row["sample_id"]))
    return rows


def count_labels(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(str(row["source_label"]) for row in rows).items()))
