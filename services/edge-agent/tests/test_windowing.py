from app.windowing import PacketEnvelope, SuspiciousWindowManager


def test_window_closes_on_packet_limit():
    manager = SuspiciousWindowManager(packet_limit=4, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.1", 12345, "8.8.8.8", 443, "TCP")

    windows = []
    for idx in range(4):
        windows.extend(
            manager.ingest(
                flow_key=flow_key,
                packet=PacketEnvelope(timestamp=idx * 0.1, tcp_flags=set(), payload_preview=f"pkt-{idx}"),
            )
        )

    assert len(windows) == 1
    assert windows[0].close_reason == "packet_limit"
    assert windows[0].packet_count == 4


def test_window_closes_on_idle_timeout_and_single_active_window():
    manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.5", 1111, "10.0.0.8", 80, "TCP")

    manager.ingest(
        flow_key=flow_key,
        packet=PacketEnvelope(timestamp=0.0, tcp_flags=set(), payload_preview="hello"),
    )
    closed = manager.flush_idle(now=1.1)

    assert len(closed) == 1
    assert closed[0].close_reason == "idle_timeout"
    assert manager.active_window_count(flow_key) == 0


def test_window_closes_on_fin_or_rst():
    manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.5", 1111, "10.0.0.8", 80, "TCP")

    closed = manager.ingest(
        flow_key=flow_key,
        packet=PacketEnvelope(timestamp=0.5, tcp_flags={"FIN"}, payload_preview="bye"),
    )

    assert len(closed) == 1
    assert closed[0].close_reason == "flow_closed"


def test_window_manager_exposes_snapshot_counts():
    manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.5", 1111, "10.0.0.8", 80, "TCP")

    manager.ingest(
        flow_key=flow_key,
        packet=PacketEnvelope(timestamp=0.0, tcp_flags=set(), payload_preview="hello"),
    )

    assert manager.snapshot_counts() == {"active_windows": 1}
