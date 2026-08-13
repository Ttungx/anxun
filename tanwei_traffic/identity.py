from __future__ import annotations

import hashlib
import json


def _endpoint_key(address: str, port: int) -> tuple[str, int]:
    return (str(address).strip(), int(port))


def build_bidirectional_flow_identity(
    *,
    source_dataset: str,
    capture_identity: str | None,
    l4_protocol: str,
    endpoint_a_address: str,
    endpoint_a_port: int,
    endpoint_b_address: str,
    endpoint_b_port: int,
    transport_stream_id: str | None = None,
) -> str:
    """Hash a direction-independent flow proxy without retaining raw endpoints."""

    endpoints = sorted(
        (
            _endpoint_key(endpoint_a_address, endpoint_a_port),
            _endpoint_key(endpoint_b_address, endpoint_b_port),
        )
    )
    identity = {
        "capture_identity": capture_identity,
        "endpoints": endpoints,
        "l4_protocol": str(l4_protocol).strip().upper(),
        "source_dataset": str(source_dataset).strip(),
        "transport_stream_id": transport_stream_id,
    }
    canonical = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
