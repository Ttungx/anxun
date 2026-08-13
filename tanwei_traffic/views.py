from __future__ import annotations

from dataclasses import dataclass
import hashlib
from statistics import fmean, pstdev

from .schema import FlowObservationV2, PacketObservationV2
from .validation import assert_no_forbidden_rendered_content, validate_observation


LLM_RENDER_VIEW_VERSION = "tanwei.llm-render/v1"
SVM_FEATURE_VIEW_VERSION = "tanwei.svm-features/v1"


def _field(value: object | None) -> str:
    return "na" if value is None else str(value)


def _packet_line(packet: PacketObservationV2) -> str:
    return (
        f"<p i={packet.index} dir={packet.direction} frame_len={_field(packet.frame_length)} "
        f"ip_len={_field(packet.ip_length)} payload_len={_field(packet.transport_payload_length)} "
        f"dt_us={_field(packet.delta_us)} flags={_field(packet.tcp_flags)} "
        f"win={_field(packet.tcp_window)} th_len={_field(packet.transport_header_length)} "
        f"udp_len={_field(packet.udp_length)} missing={','.join(packet.missing_fields) or '-'}>"
    )


def render_llm_view(observation: FlowObservationV2, *, max_packets: int = 10) -> str:
    validate_observation(observation)
    if max_packets <= 0:
        raise ValueError("max_packets must be positive")

    header = observation.flow_header
    packets = observation.packets[:max_packets]
    view_truncated = len(observation.packets) > len(packets)
    truncation_reason = header.truncation_reason or ("view_max_packets" if view_truncated else "-")
    lines = [
        (
            f"<flow view={LLM_RENDER_VIEW_VERSION} proto={header.l4_protocol.upper()} "
            f"packets={header.packet_count} bytes={header.total_bytes} "
            f"duration_us={_field(header.duration_us)} originator={header.originator_role} "
            f"truncated={str(header.truncated or view_truncated).lower()} "
            f"reason={truncation_reason} missing={','.join(observation.missing_fields) or '-'}>"
        )
    ]
    lines.extend(_packet_line(packet) for packet in packets)
    lines.extend(
        f"<fact kind={fact.kind} value={fact.value}>"
        for fact in sorted(observation.protocol_facts, key=lambda item: (item.kind, item.value))
    )
    lines.append("</flow>")
    rendered = "\n".join(lines)
    assert_no_forbidden_rendered_content(rendered)
    return rendered


def render_view_sha256(observation: FlowObservationV2, *, max_packets: int = 10) -> str:
    return hashlib.sha256(render_llm_view(observation, max_packets=max_packets).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class NumericFeatureView:
    version: str
    names: tuple[str, ...]
    values: tuple[float, ...]


def _mean(values: list[int]) -> float:
    return float(fmean(values)) if values else 0.0


def _std(values: list[int]) -> float:
    return float(pstdev(values)) if len(values) > 1 else 0.0


def to_svm_feature_view(observation: FlowObservationV2) -> NumericFeatureView:
    validate_observation(observation)
    packet_lengths = [packet.frame_length for packet in observation.packets if packet.frame_length is not None]
    deltas = [packet.delta_us for packet in observation.packets if packet.delta_us is not None]
    o2r_count = sum(packet.direction == "o2r" for packet in observation.packets)
    r2o_count = sum(packet.direction == "r2o" for packet in observation.packets)
    direction_total = o2r_count + r2o_count
    values = (
        float(observation.flow_header.packet_count),
        float(observation.flow_header.total_bytes),
        float(observation.flow_header.duration_us or 0),
        _mean(packet_lengths),
        _std(packet_lengths),
        _mean(deltas),
        _std(deltas),
        float(o2r_count / direction_total) if direction_total else 0.0,
        float(r2o_count / direction_total) if direction_total else 0.0,
        float(sum("S" in (packet.tcp_flags or "") for packet in observation.packets)),
        float(sum("R" in (packet.tcp_flags or "") for packet in observation.packets)),
    )
    names = (
        "packet_count",
        "total_bytes",
        "duration_us",
        "frame_length_mean",
        "frame_length_std",
        "delta_us_mean",
        "delta_us_std",
        "o2r_packet_ratio",
        "r2o_packet_ratio",
        "tcp_syn_count",
        "tcp_rst_count",
    )
    return NumericFeatureView(version=SVM_FEATURE_VIEW_VERSION, names=names, values=values)
