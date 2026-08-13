from __future__ import annotations

from pathlib import Path

import pytest

from tanwei_traffic import (
    FlowHeaderV2,
    FlowObservationV2,
    ObservationValidationError,
    PacketObservationV2,
    ProtocolFact,
    build_bidirectional_flow_identity,
    render_llm_view,
    render_view_sha256,
    to_svm_feature_view,
    validate_observation,
)


def _observation(*, protocol_facts: tuple[ProtocolFact, ...] = ()) -> FlowObservationV2:
    packets = (
        PacketObservationV2(
            index=0,
            direction="o2r",
            frame_length=74,
            ip_length=60,
            transport_payload_length=0,
            delta_us=0,
            tcp_flags="S",
            tcp_window=64240,
            transport_header_length=40,
        ),
        PacketObservationV2(
            index=1,
            direction="r2o",
            frame_length=74,
            ip_length=60,
            transport_payload_length=0,
            delta_us=18000,
            tcp_flags="SA",
            tcp_window=65160,
            transport_header_length=40,
        ),
    )
    return FlowObservationV2(
        sample_id="sample-1",
        task_id="encrypted-malware-traffic/v1",
        source_dataset="ustc-tfc-2016",
        source_label="Virut",
        label_provenance="capture-associated",
        capture_identity_kind="proxy",
        capture_identity="proxy-1",
        flow_identity="a" * 64,
        flow_header=FlowHeaderV2(
            l4_protocol="tcp",
            originator_role="first_observed",
            packet_count=len(packets),
            total_bytes=148,
            duration_us=18000,
        ),
        packets=packets,
        protocol_facts=protocol_facts,
    )


def test_bidirectional_identity_is_independent_of_endpoint_order() -> None:
    forward = build_bidirectional_flow_identity(
        source_dataset="ustc-tfc-2016",
        capture_identity="proxy-1",
        l4_protocol="tcp",
        endpoint_a_address="10.0.0.1",
        endpoint_a_port=51000,
        endpoint_b_address="10.0.0.2",
        endpoint_b_port=443,
        transport_stream_id="7",
    )
    reverse = build_bidirectional_flow_identity(
        source_dataset="ustc-tfc-2016",
        capture_identity="proxy-1",
        l4_protocol="TCP",
        endpoint_a_address="10.0.0.2",
        endpoint_a_port=443,
        endpoint_b_address="10.0.0.1",
        endpoint_b_port=51000,
        transport_stream_id="7",
    )

    assert forward == reverse
    assert "10.0.0" not in forward


def test_llm_view_is_deterministic_and_excludes_identity_and_labels() -> None:
    observation = _observation(protocol_facts=(ProtocolFact("tls.handshake_kind", "client_hello"),))

    first = render_llm_view(observation)
    second = render_llm_view(observation)

    assert first == second
    assert render_view_sha256(observation) == render_view_sha256(observation)
    assert "ustc" not in first.lower()
    assert "virut" not in first.lower()
    assert "sample-1" not in first
    assert "dir=o2r" in first
    assert "dir=r2o" in first


def test_renderer_marks_view_level_truncation_without_mutating_observation() -> None:
    observation = _observation()

    rendered = render_llm_view(observation, max_packets=1)

    assert "truncated=true" in rendered
    assert "reason=view_max_packets" in rendered
    assert rendered.count("<p ") == 1
    assert observation.flow_header.truncated is False


def test_svm_view_is_derived_from_same_observation() -> None:
    view = to_svm_feature_view(_observation())

    assert view.names[0:3] == ("packet_count", "total_bytes", "duration_us")
    assert view.values[0:3] == (2.0, 148.0, 18000.0)
    assert view.values[7:9] == (0.5, 0.5)


def test_validation_rejects_packet_count_skew() -> None:
    observation = _observation()
    invalid = FlowObservationV2(
        **{
            **{field: getattr(observation, field) for field in observation.__dataclass_fields__},
            "flow_header": FlowHeaderV2(
                l4_protocol="tcp",
                originator_role="first_observed",
                packet_count=3,
                total_bytes=148,
                duration_us=18000,
            ),
        }
    )

    with pytest.raises(ObservationValidationError, match="packet_count"):
        validate_observation(invalid)


@pytest.mark.parametrize(
    "fact",
    [
        ProtocolFact("tls.sni", "example.org"),
        ProtocolFact("http.status_class", "10.0.0.1"),
        ProtocolFact("http.status_class", "contains whitespace"),
    ],
)
def test_validation_rejects_unsafe_protocol_facts(fact: ProtocolFact) -> None:
    with pytest.raises(ObservationValidationError):
        validate_observation(_observation(protocol_facts=(fact,)))


def test_shared_package_has_no_heavy_or_capture_dependencies() -> None:
    source = "\n".join(path.read_text(encoding="utf-8") for path in Path("tanwei_traffic").glob("*.py"))

    for forbidden in ("import torch", "import transformers", "import pandas", "import scapy"):
        assert forbidden not in source
