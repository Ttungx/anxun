from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx
import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVICE_DIR.parents[1]
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR / "tests", ROOT, SERVICE_DIR, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app import main
from app.package_verifier import verify_seqcls_package
from app.runtime import StubEngine
from package_fixtures import EXPECTED_TASK_ID, LABELS, sample_observation, write_seqcls_package


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    async def _send() -> httpx.Response:
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await getattr(client, method)(path, **kwargs)

    return asyncio.run(_send())


def test_health_without_package_is_not_ready(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("SEQCLS_PACKAGE_DIR", raising=False)
    monkeypatch.delenv("SEQCLS_LOAD_WEIGHTS", raising=False)
    main.reset_runtime_state()
    response = _request("get", "/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ready"] is False
    assert body["enabled"] is False
    assert body["weights_loaded"] is False


def test_classify_without_package_is_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEQCLS_PACKAGE_DIR", raising=False)
    main.reset_runtime_state()
    response = _request(
        "post",
        "/v1/classify",
        json={
            "schema_version": "tanwei-seqcls-request/v1",
            "task_id": EXPECTED_TASK_ID,
            "observation": sample_observation(),
        },
    )
    assert response.status_code == 503


def test_unknown_schema_is_400(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = write_seqcls_package(tmp_path / "pkg")
    monkeypatch.setenv("SEQCLS_PACKAGE_DIR", str(package))
    main.reset_runtime_state()
    verified = verify_seqcls_package(package)
    main.configure_runtime(package=verified, engine=StubEngine(labels=verified.labels))
    response = _request(
        "post",
        "/v1/classify",
        json={"schema_version": "nope", "task_id": EXPECTED_TASK_ID, "observation": sample_observation()},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "UNKNOWN_SCHEMA"


def test_batch_limit_is_400(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = write_seqcls_package(tmp_path / "pkg")
    monkeypatch.setenv("SEQCLS_PACKAGE_DIR", str(package))
    main.reset_runtime_state()
    verified = verify_seqcls_package(package)
    main.configure_runtime(package=verified, engine=StubEngine(labels=verified.labels))
    response = _request(
        "post",
        "/v1/classify",
        json={
            "schema_version": "tanwei-seqcls-request/v1",
            "task_id": EXPECTED_TASK_ID,
            "observations": [sample_observation()] * 9,
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "BATCH_LIMIT"


def test_stub_classify_returns_uncalibrated_prediction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = write_seqcls_package(tmp_path / "pkg")
    monkeypatch.setenv("SEQCLS_PACKAGE_DIR", str(package))
    main.reset_runtime_state()
    verified = verify_seqcls_package(package)
    main.configure_runtime(package=verified, engine=StubEngine(labels=tuple(LABELS)))
    response = _request(
        "post",
        "/v1/classify",
        json={
            "schema_version": "tanwei-seqcls-request/v1",
            "task_id": EXPECTED_TASK_ID,
            "request_id": "req-1",
            "observation": sample_observation(),
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["schema_version"] == "tanwei-seqcls-prediction/v1"
    assert body["raw_label"] == "Gmail"
    assert body["score_semantics"] == "uncalibrated_softmax"
    assert body["calibration_status"] == "unestablished"
    assert "verdict" not in body
    assert set(body["label_probabilities"]) == set(LABELS)
