import sys
from pathlib import Path

import pytest


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.behavior_features import extract_behavior_features


def _threat(
    start_iso: str,
    src_port: int | str = 50000,
    byte_count: int = 800,
    packet_count: int = 6,
) -> dict:
    return {
        "id": f"threat-{src_port}-{start_iso}",
        "five_tuple": {
            "src_ip": "10.0.2.108",
            "src_port": src_port,
            "dst_ip": "23.227.199.38",
            "dst_port": 80,
            "protocol": "TCP",
        },
        "classification": {
            "final_label": "Suspicious",
            "evidence_signals": [],
        },
        "flow_metadata": {
            "start_time": start_iso,
            "end_time": start_iso,
            "packet_count": packet_count,
            "byte_count": byte_count,
            "avg_packet_size": 0,
        },
        "token_info": {},
    }


def test_single_flow_has_no_intervals():
    features = extract_behavior_features([_threat("2026-06-30T10:00:00")])

    assert features["flow_count"] == 1
    assert features["interval_distribution"] is None


def test_three_flows_at_fixed_period():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000),
            _threat("2026-06-30T10:00:16.5", src_port=50001),
            _threat("2026-06-30T10:00:33", src_port=50002),
        ]
    )

    distribution = features["interval_distribution"]
    assert distribution["median_seconds"] == pytest.approx(16.5)
    assert distribution["mean_seconds"] == pytest.approx(16.5)
    assert distribution["cv"] == pytest.approx(0.0)
    assert distribution["intervals_seconds"] == [16.5, 16.5]
    assert distribution["is_periodic"] is True


def test_counts_unique_source_ports_and_scores_burst():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000),
            _threat("2026-06-30T10:00:01", src_port="50001"),
            _threat("2026-06-30T10:00:02", src_port=50002),
        ]
    )

    assert features["unique_source_port_count"] == 3
    assert features["source_burst_score"] == pytest.approx(1.0)


def test_sums_byte_and_packet_totals_from_flow_metadata():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000, byte_count=800, packet_count=6),
            _threat("2026-06-30T10:00:01", src_port=50001, byte_count=1200, packet_count=10),
            _threat("2026-06-30T10:00:02", src_port=50002, byte_count=0, packet_count=1),
        ]
    )

    assert features["total_byte_count"] == 2000
    assert features["total_packet_count"] == 17


def test_bad_metadata_counts_and_ports_are_ignored_or_zeroed():
    features = extract_behavior_features(
        [
            {**_threat("2026-06-30T10:00:00", src_port=None), "flow_metadata": None},
            {**_threat("2026-06-30T10:00:01", src_port="bad"), "flow_metadata": "bad"},
            _threat("2026-06-30T10:00:02", src_port="50002", byte_count="400", packet_count="5"),
            _threat("2026-06-30T10:00:03", src_port=50003, byte_count=-1, packet_count=-2),
            _threat("2026-06-30T10:00:04", src_port=50003.2, byte_count=float("nan"), packet_count="nan"),
            {"five_tuple": None},
        ]
    )

    assert features["flow_count"] == 6
    assert features["unique_source_port_count"] == 2
    assert features["total_byte_count"] == 400
    assert features["total_packet_count"] == 5
    assert features["source_burst_score"] == pytest.approx(0.333)


def test_random_intervals_not_periodic():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000),
            _threat("2026-06-30T10:01:00", src_port=50001),
            _threat("2026-06-30T10:01:02", src_port=50002),
            _threat("2026-06-30T10:01:40", src_port=50003),
        ]
    )

    distribution = features["interval_distribution"]
    assert distribution["mean_seconds"] == pytest.approx(33.333)
    assert distribution["cv"] == pytest.approx(0.717)
    assert distribution["is_periodic"] is False


def test_malformed_flow_metadata_is_ignored():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000),
            {**_threat("2026-06-30T10:00:03", src_port=50001), "flow_metadata": None},
            {**_threat("2026-06-30T10:00:05", src_port=50002), "flow_metadata": "bad"},
            _threat("2026-06-30T10:00:10", src_port=50003),
        ]
    )

    assert features["flow_count"] == 4
    assert features["interval_distribution"] == {
        "intervals_seconds": [10.0],
        "median_seconds": 10.0,
        "mean_seconds": 10.0,
        "cv": 0.0,
        "is_periodic": True,
    }


def test_is_periodic_uses_reported_cv_threshold():
    features = extract_behavior_features(
        [
            _threat("2026-06-30T10:00:00", src_port=50000),
            _threat("2026-06-30T10:01:40", src_port=50001),
            _threat("2026-06-30T10:04:09.875", src_port=50002),
        ]
    )

    distribution = features["interval_distribution"]
    assert distribution["intervals_seconds"] == [100.0, 149.875]
    assert distribution["mean_seconds"] == pytest.approx(124.938)
    assert distribution["cv"] == pytest.approx(0.2)
    assert distribution["is_periodic"] is False
