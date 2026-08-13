from __future__ import annotations

import hashlib
import math
import os
from typing import Any

SIGNAL_MAPPING_VERSION = "tanwei-seqcls-signal/v1"
PREDICTION_SCHEMA = "tanwei-seqcls-prediction/v1"
SEQCLS_TASK_ID = "encrypted-malware-traffic/v1"


class SeqClsMappingError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def seqcls_shadow_enabled() -> bool:
    return os.environ.get("ENABLE_SEQCLS_SHADOW", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def map_prediction_to_signal(prediction: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(prediction, dict):
        raise SeqClsMappingError("INVALID_PREDICTION", "prediction must be an object")
    if str(prediction.get("schema_version") or "") != PREDICTION_SCHEMA:
        raise SeqClsMappingError("UNKNOWN_SCHEMA", "prediction schema_version mismatch")

    raw_label = str(prediction.get("raw_label") or "").strip()
    probabilities = prediction.get("label_probabilities")
    raw_score = prediction.get("score_value")
    if not raw_label:
        raise SeqClsMappingError("UNKNOWN_LABEL", "raw_label is required")
    if not isinstance(probabilities, dict) or raw_label not in probabilities:
        raise SeqClsMappingError("UNKNOWN_LABEL", "raw_label is missing from label_probabilities")
    if raw_score is None:
        raise SeqClsMappingError("NON_FINITE_SCORE", "score_value is required")
    try:
        score = float(raw_score)
    except (TypeError, ValueError) as exc:
        raise SeqClsMappingError("NON_FINITE_SCORE", "score_value must be numeric") from exc
    if not math.isfinite(score):
        raise SeqClsMappingError("NON_FINITE_SCORE", "score_value must be finite")
    for label, probability in probabilities.items():
        try:
            numeric = float(probability)
        except (TypeError, ValueError) as exc:
            raise SeqClsMappingError("NON_FINITE_SCORE", f"probability for {label} is not numeric") from exc
        if not math.isfinite(numeric):
            raise SeqClsMappingError("NON_FINITE_SCORE", f"probability for {label} is not finite")

    if str(prediction.get("score_semantics") or "") != "uncalibrated_softmax":
        raise SeqClsMappingError("SCORE_SEMANTICS", "score_semantics must be uncalibrated_softmax")
    if str(prediction.get("calibration_status") or "") != "unestablished":
        raise SeqClsMappingError("CALIBRATION", "calibration_status must be unestablished")

    return {
        "schema_version": SIGNAL_MAPPING_VERSION,
        "package_id": prediction.get("package_id"),
        "manifest_digest": prediction.get("manifest_digest"),
        "task_id": prediction.get("task_id"),
        "view_version": prediction.get("view_version"),
        "view_sha256": prediction.get("view_sha256"),
        "mapping_version": str(prediction.get("mapping_version") or SIGNAL_MAPPING_VERSION),
        "raw_label": raw_label,
        "label_probabilities": {
            str(label): float(probability) for label, probability in probabilities.items()
        },
        "score_value": score,
        "score_semantics": "uncalibrated_softmax",
        "calibration_status": "unestablished",
        "decision_effect": "shadow_only",
        "admission_eligible": False,
        "provider_latency_ms": prediction.get("latency_ms"),
        "request_id": prediction.get("request_id"),
    }


def observation_from_window(scheduled: Any, *, task_id: str = SEQCLS_TASK_ID) -> dict[str, Any]:
    flow_key = getattr(scheduled, "flow_key", ("", 0, "", 0, "TCP"))
    src_ip, src_port, dst_ip, dst_port, protocol = flow_key
    packet_count = max(int(getattr(scheduled, "packet_count", 0) or 0), 1)
    window_id = str(getattr(scheduled, "window_id", "") or "window")
    flow_identity = hashlib.sha256(
        f"{task_id}:{src_ip}:{src_port}:{dst_ip}:{dst_port}:{protocol}:{window_id}".encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "tanwei.flow-observation/v2",
        "sample_id": hashlib.sha256(f"{task_id}:{flow_identity}".encode("utf-8")).hexdigest(),
        "task_id": task_id,
        "source_dataset": "edge-live",
        "source_label": "unknown",
        "label_provenance": "runtime-unlabeled",
        "capture_identity_kind": "unavailable",
        "capture_identity": None,
        "flow_identity": flow_identity,
        "flow_header": {
            "l4_protocol": str(protocol or "TCP"),
            "originator_role": "unknown",
            "packet_count": packet_count,
            "total_bytes": int(getattr(scheduled, "byte_count", 0) or 0),
            "duration_us": 0,
            "truncated": False,
            "truncation_reason": None,
        },
        "packets": [{"index": index, "direction": "unknown"} for index in range(packet_count)],
        "protocol_facts": [],
        "missing_fields": ("capture_identity",),
    }


def record_seqcls_shadow(task: Any, record: dict[str, Any]) -> None:
    records = getattr(task, "seqcls_shadow_records", None)
    if not isinstance(records, list):
        records = []
        task.seqcls_shadow_records = records
    records.append(record)
    counters = dict(getattr(task, "stage_counters", None) or {})
    counters["seqcls_shadow_records"] = len(records)
    counters["last_seqcls_shadow"] = {
        "decision_effect": record.get("decision_effect"),
        "raw_label": record.get("raw_label"),
        "error_code": record.get("error_code"),
    }
    task.stage_counters = counters


async def maybe_record_seqcls_shadow(
    task: Any,
    scheduled: Any,
    client: Any,
    *,
    task_id: str = SEQCLS_TASK_ID,
) -> None:
    if not seqcls_shadow_enabled() or client is None:
        return
    try:
        prediction = await client.classify(
            task_id=task_id,
            observation=observation_from_window(scheduled, task_id=task_id),
        )
        signal = map_prediction_to_signal(prediction)
        record_seqcls_shadow(task, signal)
    except Exception as exc:
        error_code = getattr(exc, "error_code", None) or getattr(exc, "code", None) or "SEQCLS_SHADOW_FAILED"
        record_seqcls_shadow(
            task,
            {
                "schema_version": SIGNAL_MAPPING_VERSION,
                "decision_effect": "shadow_only",
                "admission_eligible": False,
                "error_code": str(error_code),
                "message": str(exc),
            },
        )
