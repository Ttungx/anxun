from __future__ import annotations

import time
import uuid
from typing import Any

from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import (
    PREDICTION_SCHEMA,
    REQUEST_SCHEMA,
    SIGNAL_MAPPING_VERSION,
    Settings,
    get_settings,
)
from .materializer import MaterializationError, materialize_view, observation_from_dict
from .package_verifier import PackageVerificationError, VerifiedPackage, verify_seqcls_package
from .runtime import (
    RuntimeUnavailable,
    SeqClsEngine,
    UnloadedEngine,
    prediction_from_logits,
    try_load_torch_engine,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    reset_runtime_state()
    yield


app = FastAPI(title="Central Edge SEQ_CLS Service", version="1.0.0", lifespan=lifespan)

_settings: Settings | None = None
_package: VerifiedPackage | None = None
_package_error: PackageVerificationError | None = None
_engine: SeqClsEngine = UnloadedEngine()
_load_state = "unloaded"
_device = "none"


def reset_runtime_state() -> None:
    global _settings, _package, _package_error, _engine, _load_state, _device
    get_settings.cache_clear()
    _settings = get_settings()
    _package = None
    _package_error = None
    _engine = UnloadedEngine()
    _load_state = "unloaded"
    _device = "none"
    _bootstrap()


def configure_runtime(
    *,
    package: VerifiedPackage,
    engine: SeqClsEngine,
    load_state: str = "loaded",
    device: str = "stub",
) -> None:
    global _package, _package_error, _engine, _load_state, _device
    _package = package
    _package_error = None
    _engine = engine
    _load_state = load_state
    _device = device


def _bootstrap() -> None:
    global _package, _package_error, _engine, _load_state, _device
    settings = _current_settings()
    if not settings.package_dir:
        _package_error = PackageVerificationError("PACKAGE_MISSING", "SEQCLS_PACKAGE_DIR is empty")
        _load_state = "unloaded"
        return
    try:
        _package = verify_seqcls_package(
            settings.package_dir,
            expected_package_id=settings.expected_package_id,
        )
        _package_error = None
    except PackageVerificationError as exc:
        _package = None
        _package_error = exc
        _load_state = "failed"
        return

    if not settings.load_weights:
        _engine = UnloadedEngine("SEQCLS_LOAD_WEIGHTS=false")
        _load_state = "unloaded"
        _device = "none"
        return
    try:
        _engine = try_load_torch_engine(
            _package,
            base_model_path=settings.base_model_path,
            device=settings.device,
        )
        _load_state = "loaded"
        _device = settings.device
    except RuntimeUnavailable as exc:
        _engine = UnloadedEngine(exc.message)
        _load_state = "failed"
        _device = "none"


def _current_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = get_settings()
    return _settings


def _verify_api_key(authorization: str | None) -> None:
    settings = _current_settings()
    if not settings.api_key:
        return
    if authorization != f"Bearer {settings.api_key}":
        raise HTTPException(status_code=401, detail={"error_code": "UNAUTHORIZED", "message": "Unauthorized"})


def _health_payload() -> dict[str, Any]:
    settings = _current_settings()
    ready = _package is not None and _load_state == "loaded"
    status = "ok" if ready else ("invalid" if _package_error is not None else "not_ready")
    return {
        "status": status,
        "service": "central-edge-seqcls-service",
        "enabled": False,
        "ready": ready,
        "package_id": settings.expected_package_id if _package is None else _package.package_id,
        "manifest_digest": None if _package is None else _package.manifest_digest,
        "task_id": None if _package is None else _package.task_id,
        "device": _device,
        "load_state": _load_state,
        "weights_loaded": _load_state == "loaded",
        "error_code": None if _package_error is None else _package_error.code,
        "error_message": None if _package_error is None else _package_error.message,
    }


@app.get("/health")
async def health() -> dict[str, Any]:
    return _health_payload()


def _reject(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"error_code": code, "message": message})


def _classify_one(payload: dict[str, Any], *, request_id: str) -> dict[str, Any]:
    settings = _current_settings()
    if _package_error is not None or _package is None:
        code = _package_error.code if _package_error is not None else "PACKAGE_MISSING"
        message = _package_error.message if _package_error is not None else "SEQ_CLS package is not loaded"
        raise _reject(503, code, message)

    schema_version = str(payload.get("schema_version") or "")
    if schema_version != REQUEST_SCHEMA:
        raise _reject(400, "UNKNOWN_SCHEMA", f"schema_version must be {REQUEST_SCHEMA}")

    task_id = str(payload.get("task_id") or "").strip()
    if not task_id:
        raise _reject(400, "MISSING_FIELD", "task_id is required")
    if task_id != _package.task_id:
        raise _reject(400, "TASK_MISMATCH", f"task_id {task_id!r} does not match package")

    observations = payload.get("observations")
    if observations is not None:
        if not isinstance(observations, list):
            raise _reject(400, "INVALID_BATCH", "observations must be a list")
        if len(observations) > settings.max_batch:
            raise _reject(400, "BATCH_LIMIT", f"batch exceeds SEQCLS_MAX_BATCH={settings.max_batch}")
        if len(observations) != 1:
            raise _reject(400, "BATCH_LIMIT", "this endpoint currently accepts exactly one observation")
        observation_payload = observations[0]
    else:
        observation_payload = payload.get("observation")

    try:
        observation = observation_from_dict(observation_payload)
        materialized = materialize_view(observation, max_packets=settings.max_packets)
    except MaterializationError as exc:
        raise _reject(400, exc.code, exc.message) from exc

    started = time.perf_counter()
    try:
        logits = _engine.classify_view(materialized["view_text"])
        raw_label, label_probabilities, score_value = prediction_from_logits(
            logits,
            labels=_package.labels,
        )
    except RuntimeUnavailable as exc:
        raise _reject(503, exc.code, exc.message) from exc
    latency_ms = (time.perf_counter() - started) * 1000

    return {
        "schema_version": PREDICTION_SCHEMA,
        "package_id": _package.package_id,
        "manifest_digest": _package.manifest_digest,
        "task_id": _package.task_id,
        "view_version": materialized["view_version"],
        "view_sha256": materialized["view_sha256"],
        "mapping_version": SIGNAL_MAPPING_VERSION,
        "raw_label": raw_label,
        "label_probabilities": label_probabilities,
        "score_value": score_value,
        "score_semantics": "uncalibrated_softmax",
        "calibration_status": "unestablished",
        "latency_ms": round(latency_ms, 3),
        "request_id": request_id,
    }


@app.post("/v1/classify")
async def classify(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _verify_api_key(authorization)
    try:
        payload = await request.json()
    except Exception as exc:
        raise _reject(400, "INVALID_JSON", "Request body must be a JSON object") from exc
    if not isinstance(payload, dict):
        raise _reject(400, "INVALID_JSON", "Request body must be a JSON object")

    request_id = str(payload.get("request_id") or uuid.uuid4())
    body = _classify_one(payload, request_id=request_id)
    return JSONResponse(status_code=200, content=body)
