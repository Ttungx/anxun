from __future__ import annotations

import re

from .schema import FLOW_OBSERVATION_SCHEMA_VERSION, FlowObservationV2


class ObservationValidationError(ValueError):
    """Raised when a canonical observation violates its semantic contract."""


ALLOWED_PROTOCOL_FACT_KINDS = frozenset(
    {
        "dns.message_kind",
        "http.method_class",
        "http.status_class",
        "tls.handshake_kind",
    }
)
_SAFE_FACT_VALUE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_IPV4 = re.compile(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
_MAC = re.compile(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}:){5}[0-9a-f]{2}(?![0-9a-f])")
_FORBIDDEN_TEXT_MARKERS = (
    "ip.src",
    "ip.dst",
    "mac",
    "raw_payload",
    "payload_hex",
    "payload=",
    "raw_bytes",
    "packet_hex",
    "frame.time",
    "stream_id",
)


def _require_non_negative(name: str, value: int | None) -> None:
    if value is not None and value < 0:
        raise ObservationValidationError(f"{name} must be non-negative")


def validate_observation(observation: FlowObservationV2) -> None:
    if observation.schema_version != FLOW_OBSERVATION_SCHEMA_VERSION:
        raise ObservationValidationError(f"Unsupported schema version: {observation.schema_version}")
    if not observation.sample_id or not observation.task_id or not observation.flow_identity:
        raise ObservationValidationError("sample_id, task_id and flow_identity are required")
    if observation.capture_identity_kind == "unavailable" and observation.capture_identity is not None:
        raise ObservationValidationError("unavailable capture identity must not carry a value")
    if observation.capture_identity_kind != "unavailable" and not observation.capture_identity:
        raise ObservationValidationError("capture identity value is required for the declared kind")

    header = observation.flow_header
    if header.originator_role not in {"first_observed", "unknown"}:
        raise ObservationValidationError("invalid originator role")
    _require_non_negative("packet_count", header.packet_count)
    _require_non_negative("total_bytes", header.total_bytes)
    _require_non_negative("duration_us", header.duration_us)
    if header.packet_count != len(observation.packets):
        raise ObservationValidationError("flow header packet_count does not match packets")
    if header.truncated and not header.truncation_reason:
        raise ObservationValidationError("truncated observations require a reason")
    if not header.truncated and header.truncation_reason is not None:
        raise ObservationValidationError("non-truncated observations must not carry a truncation reason")

    for expected_index, packet in enumerate(observation.packets):
        if packet.index != expected_index:
            raise ObservationValidationError("packet indexes must be contiguous capture order")
        if packet.direction not in {"o2r", "r2o", "unknown"}:
            raise ObservationValidationError(f"invalid packet direction: {packet.direction}")
        for name in (
            "frame_length",
            "ip_length",
            "transport_payload_length",
            "delta_us",
            "tcp_window",
            "transport_header_length",
            "udp_length",
        ):
            _require_non_negative(name, getattr(packet, name))

    for fact in observation.protocol_facts:
        if fact.kind not in ALLOWED_PROTOCOL_FACT_KINDS:
            raise ObservationValidationError(f"protocol fact kind is not allowlisted: {fact.kind}")
        if not _SAFE_FACT_VALUE.fullmatch(fact.value):
            raise ObservationValidationError(f"unsafe protocol fact value for {fact.kind}")
        if _IPV4.search(fact.value) or _MAC.search(fact.value):
            raise ObservationValidationError(f"identity-like protocol fact value for {fact.kind}")


def assert_no_forbidden_rendered_content(text: str) -> None:
    lowered = text.lower()
    for marker in _FORBIDDEN_TEXT_MARKERS:
        if marker in lowered:
            raise ObservationValidationError(f"forbidden rendered marker: {marker}")
    if _IPV4.search(text) or _MAC.search(text):
        raise ObservationValidationError("identity-like value leaked into rendered view")
