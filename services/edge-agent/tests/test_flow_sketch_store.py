from app.flow_sketch_store import FlowSketchStore


def test_flow_sketch_store_marks_flow_prefilter_ready_after_min_packets():
    store = FlowSketchStore(min_packets_before_prefilter=3)
    key = ("10.0.0.1", 1234, "8.8.8.8", 443, "TCP")

    assert store.ingest_packet(key, packet_size=100, timestamp=0.0, tcp_flags={"SYN"}) is False
    assert store.ingest_packet(key, packet_size=120, timestamp=0.1, tcp_flags={"ACK"}) is False
    assert store.ingest_packet(key, packet_size=80, timestamp=0.2, tcp_flags={"PSH"}) is True
