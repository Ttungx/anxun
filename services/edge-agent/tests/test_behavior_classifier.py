import sys
from pathlib import Path


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.behavior_classifier import classify_behavior


def _features(
    *,
    flow_count: int = 3,
    is_periodic=True,
    source_burst_score=1.0,
    total_packet_count: int = 18,
    total_byte_count: int = 3600,
) -> dict:
    return {
        "flow_count": flow_count,
        "unique_source_port_count": flow_count,
        "total_byte_count": total_byte_count,
        "total_packet_count": total_packet_count,
        "source_burst_score": source_burst_score,
        "interval_distribution": {
            "intervals_seconds": [16.5, 16.5],
            "median_seconds": 16.5,
            "mean_seconds": 16.5,
            "cv": 0.0,
            "is_periodic": is_periodic,
        },
    }


def _scan_features(
    *,
    flow_count: int = 8,
    is_periodic=False,
    source_burst_score=0.92,
    median_seconds=1.2,
    cv=0.8,
    total_packet_count: int = 16,
    total_byte_count: int = 4096,
) -> dict:
    features = _features(
        flow_count=flow_count,
        is_periodic=is_periodic,
        source_burst_score=source_burst_score,
        total_packet_count=total_packet_count,
        total_byte_count=total_byte_count,
    )
    features["interval_distribution"] = {
        "intervals_seconds": [0.2, 1.2, 2.8],
        "median_seconds": median_seconds,
        "mean_seconds": 1.4,
        "cv": cv,
        "is_periodic": is_periodic,
    }
    return features


def test_periodic_low_volume_suspicious_behavior_upgrades_to_c2():
    result = classify_behavior(_features(), base_label="Suspicious")

    assert result["refined_label"] == "C2"
    assert result["refined_confidence"] == 0.86
    assert "c2_beacon" in result["classification_reason"]
    assert "periodic" in result["classification_reason"]
    assert "flow_count=3" in result["classification_reason"]
    assert "source_burst_score=1.0" in result["classification_reason"]
    assert "total_packet_count=18" in result["classification_reason"]
    assert "total_byte_count=3600" in result["classification_reason"]


def test_non_periodic_suspicious_behavior_keeps_base_label():
    result = classify_behavior(_features(is_periodic=False), base_label="Suspicious")

    assert result == {
        "refined_label": "Suspicious",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_high_volume_periodic_suspicious_behavior_keeps_base_label():
    result = classify_behavior(
        _features(flow_count=3, total_packet_count=31, total_byte_count=3600),
        base_label="Suspicious",
    )

    assert result["refined_label"] == "Suspicious"
    assert result["classification_reason"] == "behavior_rule: no_refinement"


def test_malformed_negative_c2_inputs_preserve_base_label():
    for field_name in (
        "flow_count",
        "source_burst_score",
        "total_packet_count",
        "total_byte_count",
    ):
        features = _features(
            flow_count=3,
            source_burst_score=1.0,
            total_packet_count=18,
            total_byte_count=3600,
        )
        features[field_name] = -1

        result = classify_behavior(features, base_label="Suspicious")

        assert result == {
            "refined_label": "Suspicious",
            "refined_confidence": 0.5,
            "classification_reason": "behavior_rule: no_refinement",
        }


def test_c2_boundary_inputs_outside_rule_preserve_base_label():
    examples = (
        _features(flow_count=2, total_packet_count=18, total_byte_count=3600),
        _features(source_burst_score=1.01),
        _features(flow_count=3, total_byte_count=6145),
    )

    for features in examples:
        result = classify_behavior(features, base_label="Suspicious")

        assert result == {
            "refined_label": "Suspicious",
            "refined_confidence": 0.5,
            "classification_reason": "behavior_rule: no_refinement",
        }


def test_non_dict_features_preserve_base_label():
    result = classify_behavior("bad", base_label="Suspicious")

    assert result == {
        "refined_label": "Suspicious",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_non_suspicious_base_label_is_preserved_even_when_periodic():
    result = classify_behavior(_features(), base_label="Exploit")

    assert result == {
        "refined_label": "Exploit",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_missing_or_malformed_interval_distribution_preserves_base_label():
    for interval_distribution in (None, "bad", {"is_periodic": "true"}, {}):
        features = _features()
        features["interval_distribution"] = interval_distribution

        result = classify_behavior(features, base_label="Suspicious")

        assert result == {
            "refined_label": "Suspicious",
            "refined_confidence": 0.5,
            "classification_reason": "behavior_rule: no_refinement",
        }


def test_high_burst_short_non_periodic_suspicious_behavior_upgrades_to_scan():
    result = classify_behavior(_scan_features(), base_label="Suspicious")

    assert result["refined_label"] == "Scan"
    assert result["refined_confidence"] == 0.82
    assert "scan_burst" in result["classification_reason"]
    assert "flow_count=8" in result["classification_reason"]
    assert "source_burst_score=0.92" in result["classification_reason"]
    assert "median_seconds=1.2" in result["classification_reason"]
    assert "cv=0.8" in result["classification_reason"]


def test_scan_rule_does_not_require_total_byte_count():
    features = _scan_features()
    features.pop("total_byte_count")

    result = classify_behavior(features, base_label="Suspicious")

    assert result["refined_label"] == "Scan"
    assert result["refined_confidence"] == 0.82


def test_scan_rule_requires_boolean_is_periodic():
    for is_periodic in (None, "false", 0):
        features = _scan_features()
        if is_periodic is None:
            features["interval_distribution"].pop("is_periodic")
        else:
            features["interval_distribution"]["is_periodic"] = is_periodic

        result = classify_behavior(features, base_label="Suspicious")

        assert result == {
            "refined_label": "Suspicious",
            "refined_confidence": 0.5,
            "classification_reason": "behavior_rule: no_refinement",
        }


def test_negative_total_byte_count_preserves_base_label_for_scan():
    result = classify_behavior(
        _scan_features(total_byte_count=-1),
        base_label="Suspicious",
    )

    assert result == {
        "refined_label": "Suspicious",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_periodic_c2_like_behavior_upgrades_to_c2_not_scan():
    result = classify_behavior(
        _scan_features(
            flow_count=5,
            is_periodic=True,
            source_burst_score=0.9,
            median_seconds=1.2,
            cv=0.6,
            total_packet_count=10,
            total_byte_count=2000,
        ),
        base_label="Suspicious",
    )

    assert result["refined_label"] == "C2"
    assert result["refined_confidence"] == 0.86
    assert "c2_beacon" in result["classification_reason"]
    assert "scan_burst" not in result["classification_reason"]


def test_short_low_burst_suspicious_behavior_keeps_base_label():
    result = classify_behavior(
        _scan_features(source_burst_score=0.79),
        base_label="Suspicious",
    )

    assert result == {
        "refined_label": "Suspicious",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_high_burst_long_median_interval_keeps_base_label():
    result = classify_behavior(
        _scan_features(median_seconds=2.1),
        base_label="Suspicious",
    )

    assert result == {
        "refined_label": "Suspicious",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_non_suspicious_base_label_is_preserved_even_when_scan_like():
    result = classify_behavior(_scan_features(), base_label="Benign")

    assert result == {
        "refined_label": "Benign",
        "refined_confidence": 0.5,
        "classification_reason": "behavior_rule: no_refinement",
    }


def test_malformed_scan_interval_values_preserve_base_label():
    examples = (
        {"median_seconds": "bad", "cv": 0.8, "is_periodic": False},
        {"median_seconds": 1.2, "cv": "bad", "is_periodic": True},
        {"cv": 0.8, "is_periodic": False},
        {"median_seconds": 1.2, "is_periodic": True},
        "bad",
    )

    for interval_distribution in examples:
        features = _scan_features(source_burst_score=1.2)
        features["interval_distribution"] = interval_distribution

        result = classify_behavior(features, base_label="Suspicious")

        assert result == {
            "refined_label": "Suspicious",
            "refined_confidence": 0.5,
            "classification_reason": "behavior_rule: no_refinement",
        }
