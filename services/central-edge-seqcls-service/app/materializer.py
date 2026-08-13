from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

def _discover_root() -> Path:
    here = Path(__file__).resolve()
    for candidate in (here.parents[3], here.parents[1], Path("/app"), Path.cwd()):
        if (candidate / "tanwei_traffic").is_dir():
            return candidate
    return here.parents[3]


ROOT = _discover_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tanwei_traffic import (  # noqa: E402
    FLOW_OBSERVATION_SCHEMA_VERSION,
    FlowHeaderV2,
    FlowObservationV2,
    PacketObservationV2,
    ProtocolFact,
    render_llm_view,
    render_view_sha256,
    validate_observation,
)
from tanwei_traffic.validation import ObservationValidationError  # noqa: E402

from .config import EXPECTED_OBSERVATION_SCHEMA, EXPECTED_VIEW_VERSION


class MaterializationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _require_finite(name: str, value: Any) -> Any:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    if not math.isfinite(float(value)):
        raise MaterializationError("NON_FINITE", f"{name} must be a finite number")
    return value


def _optional_int(name: str, value: Any) -> int | None:
    if value is None:
        return None
    value = _require_finite(name, value)
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise MaterializationError("INVALID_FIELD", f"{name} must be an integer") from exc


def observation_from_dict(payload: Any) -> FlowObservationV2:
    if not isinstance(payload, dict):
        raise MaterializationError("INVALID_OBSERVATION", "observation must be a JSON object")
    header_raw = payload.get("flow_header")
    packets_raw = payload.get("packets")
    if not isinstance(header_raw, dict):
        raise MaterializationError("MISSING_FIELD", "flow_header is required")
    if not isinstance(packets_raw, list):
        raise MaterializationError("MISSING_FIELD", "packets must be a list")

    schema_version = str(payload.get("schema_version") or FLOW_OBSERVATION_SCHEMA_VERSION)
    if schema_version != EXPECTED_OBSERVATION_SCHEMA:
        raise MaterializationError("SCHEMA_MISMATCH", f"unsupported observation schema: {schema_version}")

    packets: list[PacketObservationV2] = []
    for item in packets_raw:
        if not isinstance(item, dict):
            raise MaterializationError("INVALID_PACKET", "each packet must be an object")
        missing = item.get("missing_fields") or ()
        packets.append(
            PacketObservationV2(
                index=int(_require_finite("index", item.get("index", len(packets)))),
                direction=str(item.get("direction") or "unknown"),
                frame_length=_optional_int("frame_length", item.get("frame_length")),
                ip_length=_optional_int("ip_length", item.get("ip_length")),
                transport_payload_length=_optional_int(
                    "transport_payload_length", item.get("transport_payload_length")
                ),
                delta_us=_optional_int("delta_us", item.get("delta_us")),
                tcp_flags=None if item.get("tcp_flags") is None else str(item.get("tcp_flags")),
                tcp_window=_optional_int("tcp_window", item.get("tcp_window")),
                transport_header_length=_optional_int(
                    "transport_header_length", item.get("transport_header_length")
                ),
                udp_length=_optional_int("udp_length", item.get("udp_length")),
                missing_fields=tuple(str(field) for field in missing),
            )
        )

    facts = []
    for item in payload.get("protocol_facts") or ():
        if not isinstance(item, dict):
            raise MaterializationError("INVALID_FACT", "protocol_facts entries must be objects")
        facts.append(ProtocolFact(kind=str(item.get("kind") or ""), value=str(item.get("value") or "")))

    observation = FlowObservationV2(
        sample_id=str(payload.get("sample_id") or ""),
        task_id=str(payload.get("task_id") or ""),
        source_dataset=str(payload.get("source_dataset") or "edge-live"),
        source_label=str(payload.get("source_label") or "unknown"),
        label_provenance=str(payload.get("label_provenance") or "runtime-unlabeled"),
        capture_identity_kind=payload.get("capture_identity_kind") or "unavailable",
        capture_identity=payload.get("capture_identity"),
        flow_identity=str(payload.get("flow_identity") or ""),
        flow_header=FlowHeaderV2(
            l4_protocol=str(header_raw.get("l4_protocol") or ""),
            originator_role=header_raw.get("originator_role") or "unknown",
            packet_count=int(_require_finite("packet_count", header_raw.get("packet_count", len(packets)))),
            total_bytes=int(_require_finite("total_bytes", header_raw.get("total_bytes", 0))),
            duration_us=_optional_int("duration_us", header_raw.get("duration_us")),
            truncated=bool(header_raw.get("truncated", False)),
            truncation_reason=header_raw.get("truncation_reason"),
        ),
        packets=tuple(packets),
        protocol_facts=tuple(facts),
        missing_fields=tuple(str(field) for field in (payload.get("missing_fields") or ())),
        schema_version=schema_version,
    )
    try:
        validate_observation(observation)
    except ObservationValidationError as exc:
        raise MaterializationError("INVALID_OBSERVATION", str(exc)) from exc
    return observation


def materialize_view(observation: FlowObservationV2, *, max_packets: int = 10) -> dict[str, str]:
    try:
        view_text = render_llm_view(observation, max_packets=max_packets)
        view_digest = render_view_sha256(observation, max_packets=max_packets)
    except (ObservationValidationError, ValueError) as exc:
        raise MaterializationError("MATERIALIZE_FAILED", str(exc)) from exc
    return {
        "view_version": EXPECTED_VIEW_VERSION,
        "view_text": view_text,
        "view_sha256": view_digest,
    }
