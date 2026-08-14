import pytest

from training.adapter_pipeline.scripts.probe_frozen_representations import (
    classification_metrics,
    rich_observation_features,
    select_rows_per_label,
)


def test_select_rows_per_label_requires_balanced_support() -> None:
    rows = [
        {"source_label": "A", "sample_id": "a1"},
        {"source_label": "B", "sample_id": "b1"},
        {"source_label": "A", "sample_id": "a2"},
    ]

    assert [row["sample_id"] for row in select_rows_per_label(
        rows, labels=["A", "B"], rows_per_label=1
    )] == ["a1", "b1"]
    with pytest.raises(ValueError, match="Not enough rows"):
        select_rows_per_label(rows, labels=["A", "B"], rows_per_label=2)


def test_classification_metrics_reports_prediction_collapse() -> None:
    report = classification_metrics(
        expected=["A", "B"],
        predicted=["A", "A"],
        labels=["A", "B"],
        benign_labels=["B"],
    )

    assert report["accuracy"] == 0.5
    assert report["macro_f1"] == pytest.approx(1 / 3)
    assert report["prediction_counts"] == {"A": 2}
    assert report["benign_false_positive_rate"] == 1.0


def test_rich_observation_features_are_fixed_width_and_identity_free() -> None:
    payload = {
        "sample_id": "secret-sample",
        "capture_identity": "secret-capture",
        "flow_header": {
            "l4_protocol": "TCP",
            "originator_role": "first_observed",
            "packet_count": 1,
            "total_bytes": 100,
            "duration_us": 0,
            "truncated": False,
        },
        "packets": [
            {
                "direction": "o2r",
                "frame_length": 100,
                "ip_length": 86,
                "transport_payload_length": 46,
                "delta_us": 0,
                "tcp_flags": "AP",
                "tcp_window": 1024,
                "transport_header_length": 20,
                "udp_length": None,
                "missing_fields": [],
            }
        ],
        "protocol_facts": [],
        "missing_fields": [],
    }

    features = rich_observation_features(payload)

    assert len(features) == 180
    assert features == rich_observation_features({**payload, "sample_id": "other", "capture_identity": "other"})
