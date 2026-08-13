from __future__ import annotations

import math
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.seqcls_shadow import (
    SeqClsMappingError,
    map_prediction_to_signal,
    maybe_record_seqcls_shadow,
    seqcls_shadow_enabled,
)


def _prediction(**overrides):
    payload = {
        "schema_version": "tanwei-seqcls-prediction/v1",
        "package_id": "minicpm5-1b-ustc-seqcls-v1",
        "manifest_digest": "abc",
        "task_id": "encrypted-malware-traffic/v1",
        "view_version": "tanwei.llm-render/v1",
        "view_sha256": "def",
        "mapping_version": "tanwei-seqcls-signal/v1",
        "raw_label": "Gmail",
        "label_probabilities": {"Gmail": 0.8, "Miuref": 0.2},
        "score_value": 0.8,
        "score_semantics": "uncalibrated_softmax",
        "calibration_status": "unestablished",
        "latency_ms": 12.5,
        "request_id": "req-1",
    }
    payload.update(overrides)
    return payload


class SeqClsShadowTests(unittest.IsolatedAsyncioTestCase):
    def test_mapper_is_deterministic_and_shadow_only(self):
        first = map_prediction_to_signal(_prediction())
        second = map_prediction_to_signal(_prediction())
        self.assertEqual(first, second)
        self.assertEqual(first["decision_effect"], "shadow_only")
        self.assertFalse(first["admission_eligible"])
        self.assertEqual(first["score_semantics"], "uncalibrated_softmax")

    def test_mapper_rejects_unknown_label(self):
        with self.assertRaises(SeqClsMappingError):
            map_prediction_to_signal(_prediction(raw_label="NotALabel"))

    def test_mapper_rejects_non_finite_score(self):
        with self.assertRaises(SeqClsMappingError):
            map_prediction_to_signal(_prediction(score_value=math.inf))

    def test_shadow_gate_defaults_off(self):
        self.assertFalse(seqcls_shadow_enabled())

    async def test_disabled_shadow_does_not_call_client(self):
        called = {"count": 0}

        class BoomClient:
            async def classify(self, **kwargs):
                called["count"] += 1
                raise AssertionError("client must not be called when disabled")

        task = SimpleNamespace(stage_counters={})
        scheduled = SimpleNamespace(
            window_id="w1",
            flow_key=("1.1.1.1", 1, "2.2.2.2", 80, "TCP"),
            packet_count=2,
            byte_count=10,
        )
        await maybe_record_seqcls_shadow(task, scheduled, BoomClient())
        self.assertEqual(called["count"], 0)
        self.assertFalse(hasattr(task, "seqcls_shadow_records"))

    async def test_enabled_shadow_failure_does_not_raise(self):
        class FailingClient:
            async def classify(self, **kwargs):
                raise RuntimeError("provider down")

        task = SimpleNamespace(stage_counters={})
        scheduled = SimpleNamespace(
            window_id="w1",
            flow_key=("1.1.1.1", 1, "2.2.2.2", 80, "TCP"),
            packet_count=2,
            byte_count=10,
        )
        previous = os.environ.get("ENABLE_SEQCLS_SHADOW")
        os.environ["ENABLE_SEQCLS_SHADOW"] = "true"
        try:
            await maybe_record_seqcls_shadow(task, scheduled, FailingClient())
        finally:
            if previous is None:
                os.environ.pop("ENABLE_SEQCLS_SHADOW", None)
            else:
                os.environ["ENABLE_SEQCLS_SHADOW"] = previous
        self.assertEqual(task.seqcls_shadow_records[0]["decision_effect"], "shadow_only")
        self.assertFalse(task.seqcls_shadow_records[0]["admission_eligible"])
        self.assertIn("error_code", task.seqcls_shadow_records[0])
