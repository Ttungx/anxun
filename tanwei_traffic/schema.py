from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


FLOW_OBSERVATION_SCHEMA_VERSION = "tanwei.flow-observation/v2"
PacketDirection = Literal["o2r", "r2o", "unknown"]
CaptureIdentityKind = Literal["capture", "session", "proxy", "unavailable"]


@dataclass(frozen=True, slots=True)
class ProtocolFact:
    """Allowlisted, payload-free fact produced inside the Edge trust domain."""

    kind: str
    value: str


@dataclass(frozen=True, slots=True)
class PacketObservationV2:
    index: int
    direction: PacketDirection
    frame_length: int | None = None
    ip_length: int | None = None
    transport_payload_length: int | None = None
    delta_us: int | None = None
    tcp_flags: str | None = None
    tcp_window: int | None = None
    transport_header_length: int | None = None
    udp_length: int | None = None
    missing_fields: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FlowHeaderV2:
    l4_protocol: str
    originator_role: Literal["first_observed", "unknown"]
    packet_count: int
    total_bytes: int
    duration_us: int | None
    truncated: bool = False
    truncation_reason: str | None = None


@dataclass(frozen=True, slots=True)
class FlowObservationV2:
    sample_id: str
    task_id: str
    source_dataset: str
    source_label: str
    label_provenance: str
    capture_identity_kind: CaptureIdentityKind
    capture_identity: str | None
    flow_identity: str
    flow_header: FlowHeaderV2
    packets: tuple[PacketObservationV2, ...]
    protocol_facts: tuple[ProtocolFact, ...] = ()
    missing_fields: tuple[str, ...] = field(default_factory=tuple)
    schema_version: str = FLOW_OBSERVATION_SCHEMA_VERSION
