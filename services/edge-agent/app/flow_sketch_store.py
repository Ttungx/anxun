from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FlowSketch:
    first_seen_at: float
    last_seen_at: float
    packet_count: int = 0
    byte_count: int = 0
    last_packet_flags: set[str] | None = None
    prefilter_ready: bool = False


class FlowSketchStore:
    def __init__(self, min_packets_before_prefilter: int = 3):
        self.min_packets_before_prefilter = min_packets_before_prefilter
        self._items: dict[tuple[str, int, str, int, str], FlowSketch] = {}

    def ingest_packet(
        self,
        flow_key,
        *,
        packet_size: int,
        timestamp: float,
        tcp_flags: set[str],
    ) -> bool:
        sketch = self._items.get(flow_key)
        if sketch is None:
            sketch = FlowSketch(
                first_seen_at=timestamp,
                last_seen_at=timestamp,
                last_packet_flags=set(),
            )
            self._items[flow_key] = sketch

        sketch.last_seen_at = timestamp
        sketch.packet_count += 1
        sketch.byte_count += packet_size
        sketch.last_packet_flags = set(tcp_flags)

        if not sketch.prefilter_ready and sketch.packet_count >= self.min_packets_before_prefilter:
            sketch.prefilter_ready = True
            return True
        return False
