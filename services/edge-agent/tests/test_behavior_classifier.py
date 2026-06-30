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
