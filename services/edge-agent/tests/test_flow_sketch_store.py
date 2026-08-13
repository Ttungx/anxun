from app.flow_sketch_store import FlowSketchStore


def test_flow_sketch_store_marks_flow_prefilter_ready_after_min_packets():
    store = FlowSketchStore(min_packets_before_prefilter=3)
    key = ("10.0.0.1", 1234, "8.8.8.8", 443, "TCP")

    assert store.ingest_packet(key, packet_size=100, timestamp=0.0, tcp_flags={"SYN"}) is False
    assert store.ingest_packet(key, packet_size=120, timestamp=0.1, tcp_flags={"ACK"}) is False
    assert store.ingest_packet(key, packet_size=80, timestamp=0.2, tcp_flags={"PSH"}) is True


def test_flow_sketch_store_counts_short_flows_observed_not_ready():
    store = FlowSketchStore(min_packets_before_prefilter=3)
    short_key = ("10.0.0.1", 1, "8.8.8.8", 53, "UDP")
    ready_key = ("10.0.0.2", 2, "8.8.8.8", 443, "TCP")

    store.ingest_packet(short_key, packet_size=60, timestamp=0.0, tcp_flags=set())
    store.ingest_packet(short_key, packet_size=60, timestamp=0.1, tcp_flags=set())
    for idx in range(3):
        store.ingest_packet(ready_key, packet_size=100, timestamp=float(idx), tcp_flags={"ACK"})

    counts = store.snapshot_counts()
    assert counts["observed"] == 2
    assert counts["prefilter_ready"] == 1
    assert counts["short_flows"] == 1
    assert store.iter_short_flow_keys() == [short_key]
