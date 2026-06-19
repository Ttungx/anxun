import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

stubbed_flow_processor = sys.modules.get("app.flow_processor")
if stubbed_flow_processor is not None and not hasattr(stubbed_flow_processor, "FiveTuple"):
    sys.modules.pop("app.flow_processor", None)

from app.flow_processor import FiveTuple, Flow, FlowProcessor, PacketInfo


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
