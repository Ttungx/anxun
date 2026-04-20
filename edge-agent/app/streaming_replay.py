from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

from .runtime_types import ReplayCursor


@dataclass
class ReplayBatch:
    packets: list[dict]
    cursor: ReplayCursor


class StreamingReplayDriver:
    def __init__(self, batch_size: int = 32):
        self.batch_size = batch_size

    def iter_batches(
        self,
        packets: Iterable[dict],
        *,
        total_packets: int | None = None,
    ) -> Iterator[ReplayBatch]:
        if total_packets is None:
            packet_list = list(packets)
            total_packets = len(packet_list)
        else:
            packet_list = packets
        buffered: list[dict] = []

        for index, packet in enumerate(packet_list, start=1):
            buffered.append(packet)
            if len(buffered) == self.batch_size or index == total_packets:
                yield ReplayBatch(
                    packets=list(buffered),
                    cursor=ReplayCursor(
                        packets_ingested=index,
                        total_packets=total_packets,
                    ),
                )
                buffered.clear()
