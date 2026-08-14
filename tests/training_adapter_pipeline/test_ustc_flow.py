from __future__ import annotations

import json

import pytest

from training.adapter_pipeline.ustc_flow import (
    UstcMaterializationError,
    aggregate_ustc_flows,
    build_e0_rows,
    parse_ustc_packet,
    iter_ustc_packets,
)


LABELS = frozenset({"Cridex", "Gmail"})


def _row(*, label: str, epoch: float, src: str, sport: int, dst: str, dport: int, frame: int) -> dict[str, str]:
    return {
        "instruction": (
            "task\n<packet>: "
            f"frame.time_epoch: {epoch}, frame.number: {frame}, frame.len: 74, "
            f"ip.len: 60, ip.proto: 6, ip.src: {src}, ip.dst: {dst}, "
            f"tcp.srcport: {sport}, tcp.dstport: {dport}, tcp.stream: 7, "
            "tcp.len: 0, tcp.hdr_len: 40, tcp.flags: 0x00000012, tcp.window_size: 64240"
        ),
        "output": label,
    }


def test_packet_label_alias_is_explicit_and_bounded() -> None:
    raw_label = "The traffic category is likely to be recognized as benign."
    record = _row(
        label=raw_label,
        epoch=100.0,
        src="10.0.0.1",
        sport=50000,
        dst="8.8.8.8",
        dport=443,
        frame=1,
    )

    parsed = parse_ustc_packet(
        record,
        allowed_labels=frozenset({"benign", "malicious"}),
        label_aliases={raw_label: "benign"},
    )

    assert parsed is not None
    assert parsed.source_label == "benign"


def test_parse_and_aggregate_bidirectional_packets_without_identity_leakage() -> None:
    packets = [
        parse_ustc_packet(
            _row(label="Cridex", epoch=100.0, src="10.0.0.1", sport=50000, dst="8.8.8.8", dport=443, frame=1),
            allowed_labels=LABELS,
        ),
        parse_ustc_packet(
            _row(label="Cridex", epoch=100.02, src="8.8.8.8", sport=443, dst="10.0.0.1", dport=50000, frame=2),
            allowed_labels=LABELS,
        ),
    ]
    observations, stats = aggregate_ustc_flows(
        (packet for packet in packets if packet is not None),
        task_id="encrypted-malware-traffic/v1",
        source_dataset="ustc-tfc-2016",
        label_provenance="capture-associated",
        max_packets_per_flow=10,
    )

    assert stats["materialized_flows"] == 1
    observation = observations[0]
    assert [packet.direction for packet in observation.packets] == ["o2r", "r2o"]
    assert [packet.delta_us for packet in observation.packets] == [0, 20000]
    rows = build_e0_rows(
        observations,
        allowed_labels=("Cridex", "Gmail"),
        seed=42,
        train_ratio=1.0,
        validation_ratio=0.0,
        max_flows_per_label_per_split=256,
    )
    rendered = rows["train"][0]["llm_view"]
    assert "10.0.0.1" not in rendered
    assert "8.8.8.8" not in rendered
    assert "Cridex" not in rendered
    assert rows["train"][0]["target"] == {
        "task_id": "encrypted-malware-traffic/v1",
        "raw_label": "Cridex",
        "abstain": False,
    }
    assert rows["train"][0]["messages"][-1]["content"] == (
        '{"abstain":false,"raw_label":"Cridex","task_id":"encrypted-malware-traffic/v1"}'
    )


def test_conflicting_proxy_group_labels_fail_closed() -> None:
    packets = [
        parse_ustc_packet(
            _row(label=label, epoch=100.0, src="10.0.0.1", sport=50000, dst="8.8.8.8", dport=443, frame=index),
            allowed_labels=LABELS,
        )
        for index, label in enumerate(("Cridex", "Gmail"), start=1)
    ]

    with pytest.raises(UstcMaterializationError, match="conflicting labels"):
        aggregate_ustc_flows(
            (packet for packet in packets if packet is not None),
            task_id="encrypted-malware-traffic/v1",
            source_dataset="ustc-tfc-2016",
            label_provenance="capture-associated",
            max_packets_per_flow=10,
        )


def test_unknown_ontology_label_is_rejected() -> None:
    with pytest.raises(UstcMaterializationError, match="outside the frozen ontology"):
        parse_ustc_packet(
            _row(label="Unknown", epoch=100.0, src="10.0.0.1", sport=50000, dst="8.8.8.8", dport=443, frame=1),
            allowed_labels=LABELS,
        )


def test_e0_rows_keep_splits_disjoint_and_capped() -> None:
    observations = []
    for index in range(20):
        packet = parse_ustc_packet(
            _row(
                label="Cridex",
                epoch=100.0 + index * 3600,
                src=f"10.0.0.{index + 1}",
                sport=50000 + index,
                dst="8.8.8.8",
                dport=443,
                frame=1,
            ),
            allowed_labels=LABELS,
        )
        materialized, _ = aggregate_ustc_flows(
            [packet] if packet is not None else [],
            task_id="encrypted-malware-traffic/v1",
            source_dataset="ustc-tfc-2016",
            label_provenance="capture-associated",
            max_packets_per_flow=10,
        )
        observations.extend(materialized)

    rows = build_e0_rows(
        observations,
        allowed_labels=("Cridex", "Gmail"),
        seed=42,
        train_ratio=0.8,
        validation_ratio=0.1,
        max_flows_per_label_per_split=3,
    )
    groups = {split: {row["group_id"] for row in values} for split, values in rows.items()}
    assert all(len(values) <= 3 for values in rows.values())
    assert not groups["train"] & groups["validation"]
    assert not groups["train"] & groups["test"]
    assert not groups["validation"] & groups["test"]


def test_e0_rows_negative_cap_keeps_every_flow() -> None:
    observations = []
    for index in range(4):
        packet = parse_ustc_packet(
            _row(
                label="Cridex",
                epoch=100.0 + index * 3600,
                src=f"10.0.1.{index + 1}",
                sport=51000 + index,
                dst="8.8.4.4",
                dport=443,
                frame=1,
            ),
            allowed_labels=LABELS,
        )
        materialized, _ = aggregate_ustc_flows(
            [packet] if packet is not None else [],
            task_id="encrypted-malware-traffic/v1",
            source_dataset="ustc-tfc-2016",
            label_provenance="capture-associated",
            max_packets_per_flow=10,
        )
        observations.extend(materialized)

    rows = build_e0_rows(
        observations,
        allowed_labels=("Cridex", "Gmail"),
        seed=42,
        train_ratio=1.0,
        validation_ratio=0.0,
        max_flows_per_label_per_split=-1,
    )

    assert len(rows["train"]) == 4


def test_packet_iterator_records_unparseable_drop_reason(tmp_path) -> None:
    source = tmp_path / "rows.jsonl"
    source.write_text(
        json.dumps(_row(label="Cridex", epoch=100.0, src="10.0.0.1", sport=1, dst="8.8.8.8", dport=2, frame=1))
        + "\n"
        + json.dumps({"instruction": "missing packet marker", "output": "Cridex"})
        + "\n",
        encoding="utf-8",
    )
    stats = {}

    packets = list(iter_ustc_packets([source], allowed_labels=LABELS, audit_stats=stats))

    assert len(packets) == 1
    assert stats == {
        "source_rows_scanned": 2,
        "parsed_packet_rows": 1,
        "unparseable_packet_rows": 1,
    }
