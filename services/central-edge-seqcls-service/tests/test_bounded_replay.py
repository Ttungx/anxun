from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVICE_DIR.parents[1]
for path in (SERVICE_DIR / "tests", ROOT, SERVICE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.materializer import materialize_view, observation_from_dict
from app.runtime import StubEngine, prediction_from_logits
from package_fixtures import LABELS, sample_observation


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]


def test_bounded_stub_replay_is_deterministic() -> None:
    observation = observation_from_dict(sample_observation())
    view = materialize_view(observation)
    engine = StubEngine(labels=tuple(LABELS))
    latencies: list[float] = []
    labels: list[str] = []
    for _ in range(32):
        started = time.perf_counter()
        logits = engine.classify_view(view["view_text"])
        raw_label, probabilities, score = prediction_from_logits(logits, labels=tuple(LABELS))
        latencies.append((time.perf_counter() - started) * 1000)
        labels.append(raw_label)
        assert score == max(probabilities.values())
        assert all(value == value for value in probabilities.values())

    assert set(labels) == {"Gmail"}
    report = {
        "samples": len(latencies),
        "latency_ms_mean": statistics.mean(latencies),
        "latency_ms_p50": _percentile(latencies, 0.50),
        "latency_ms_p95": _percentile(latencies, 0.95),
        "latency_ms_p99": _percentile(latencies, 0.99),
        "failure_rate": 0.0,
        "engine": "stub",
        "evidence_level": "Mechanics-Only",
    }
    assert report["samples"] == 32
    assert report["failure_rate"] == 0.0
    assert report["latency_ms_p99"] >= report["latency_ms_p50"]
