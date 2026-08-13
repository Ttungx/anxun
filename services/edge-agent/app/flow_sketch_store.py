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

    def snapshot_counts(self) -> dict[str, int]:
        """Return coarse counters used to report per-stage progress.

        ``observed`` is the number of flows the sketch has seen so far;
        ``prefilter_ready`` is the subset that has accumulated enough packets
        to become a candidate for SVM prefiltering. The gap between the two
        is exactly the "flow sketch → flow reconstruction" window surfaced as
        independent pipeline stages to the console.

        ``short_flows`` counts observed-but-not-ready flows (< min packets);
        these never enter SVM and are the FND-01 short-flow observability unit.
        """
        observed = len(self._items)
        ready = sum(1 for sketch in self._items.values() if sketch.prefilter_ready)
        return {
            "observed": observed,
            "prefilter_ready": ready,
            "short_flows": max(0, observed - ready),
        }

    def iter_short_flow_keys(self):
        return [key for key, sketch in self._items.items() if not sketch.prefilter_ready]
