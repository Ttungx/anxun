import sys
from pathlib import Path

import pytest


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.behavior_features import extract_behavior_features


def _threat(start_iso: str, src_port: int = 50000, byte_count: int = 800) -> dict:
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
            "packet_count": 6,
            "byte_count": byte_count,
            "avg_packet_size": byte_count / 6,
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
