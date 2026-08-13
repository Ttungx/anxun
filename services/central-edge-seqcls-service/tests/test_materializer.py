from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVICE_DIR.parents[1]
for path in (SERVICE_DIR / "tests", ROOT, SERVICE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.materializer import MaterializationError, materialize_view, observation_from_dict
from package_fixtures import sample_observation


def test_materializer_is_deterministic() -> None:
    observation = observation_from_dict(sample_observation())
    first = materialize_view(observation)
    second = materialize_view(observation)
    assert first == second
    assert first["view_version"] == "tanwei.llm-render/v1"
    assert "ip.src" not in first["view_text"]


def test_non_finite_observation_rejected() -> None:
    payload = sample_observation()
    payload["flow_header"]["total_bytes"] = math.inf
    with pytest.raises(MaterializationError, match="finite"):
        observation_from_dict(payload)


def test_unknown_schema_rejected() -> None:
    payload = sample_observation()
    payload["schema_version"] = "not-a-schema"
    with pytest.raises(MaterializationError):
        observation_from_dict(payload)
