import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

stubbed_flow_processor = sys.modules.get("app.flow_processor")
if stubbed_flow_processor is not None and not hasattr(stubbed_flow_processor, "FiveTuple"):
    sys.modules.pop("app.flow_processor", None)

from app.flow_processor import FiveTuple, Flow, FlowProcessor, PacketInfo
from tanwei_traffic import render_llm_view


def test_port_features_match_svm_training_presence_flags():
    flow = Flow(
        five_tuple=FiveTuple(
            src_ip="10.0.0.5",
            src_port=50123,
            dst_ip="8.8.8.8",
            dst_port=443,
            protocol="TCP",
        )
    )
    flow.add_packet(PacketInfo(timestamp=1.0, size=70, tcp_flags=0x10))
    flow.add_packet(PacketInfo(timestamp=1.2, size=1514, tcp_flags=0x18))

    features = FlowProcessor().extract_statistical_features(flow)

    assert features["src_port_entropy"] == 1.0
    assert features["dst_port_entropy"] == 1.0
    assert features["well_known_port_ratio"] == 1.0
    assert features["high_port_ratio"] == 0.0


def test_canonical_observation_preserves_direction_order_and_relative_time():
    flow = Flow(
        five_tuple=FiveTuple(
            src_ip="10.0.0.5",
            src_port=50123,
            dst_ip="8.8.8.8",
            dst_port=443,
            protocol="TCP",
        ),
        originator_endpoint=("10.0.0.5", 50123),
    )
    flow.add_packet(
        PacketInfo(
            timestamp=1.0,
            size=74,
            tcp_flags=0x02,
            direction="o2r",
            ip_length=60,
            transport_payload_length=0,
            tcp_window=64240,
            transport_header_length=40,
        )
    )
    flow.add_packet(
        PacketInfo(
            timestamp=1.018,
            size=74,
            tcp_flags=0x12,
            direction="r2o",
            ip_length=60,
            transport_payload_length=0,
            tcp_window=65160,
            transport_header_length=40,
        )
    )

    observation = FlowProcessor().to_canonical_observation(
        flow,
        task_id="encrypted-malware-traffic/v1",
        source_dataset="runtime-shadow",
        source_label="unlabeled",
        label_provenance="runtime-unlabeled",
    )

    assert [packet.direction for packet in observation.packets] == ["o2r", "r2o"]
    assert [packet.delta_us for packet in observation.packets] == [0, 18000]
    rendered = render_llm_view(observation)
    assert "10.0.0.5" not in rendered
    assert "8.8.8.8" not in rendered
    assert "runtime-shadow" not in rendered


def test_canonical_observation_marks_physical_truncation():
    flow = Flow(
        five_tuple=FiveTuple("10.0.0.5", "8.8.8.8", 50123, 443, "TCP"),
        originator_endpoint=("10.0.0.5", 50123),
        truncated=True,
        truncation_reason="max_packet_count",
    )
    flow.add_packet(PacketInfo(timestamp=1.0, size=74, direction="o2r"))

    observation = FlowProcessor().to_canonical_observation(
        flow,
        task_id="encrypted-malware-traffic/v1",
        source_dataset="runtime-shadow",
        source_label="unlabeled",
        label_provenance="runtime-unlabeled",
    )

    assert observation.flow_header.truncated is True
    assert observation.flow_header.truncation_reason == "max_packet_count"
