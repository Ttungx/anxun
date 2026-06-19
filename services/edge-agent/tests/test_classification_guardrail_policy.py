from __future__ import annotations

import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.classification_guardrail_policy import GuardrailPolicy


def test_guardrail_policy_defaults_match_runtime_thresholds():
    policy = GuardrailPolicy()

    assert policy.low_confidence_normal_threshold == 0.8
    assert policy.scan_conflict_threshold == 0.7
    assert policy.svm_conflict_threshold == 0.9
    assert policy.smb_conflict_threshold == 0.7


def test_guardrail_policy_can_load_thresholds_from_env(monkeypatch):
    monkeypatch.setenv("GUARDRAIL_LOW_CONFIDENCE_NORMAL_THRESHOLD", "0.81")
    monkeypatch.setenv("GUARDRAIL_SCAN_CONFLICT_THRESHOLD", "0.71")
    monkeypatch.setenv("GUARDRAIL_SVM_CONFLICT_THRESHOLD", "0.91")
    monkeypatch.setenv("GUARDRAIL_SMB_CONFLICT_THRESHOLD", "0.72")

    policy = GuardrailPolicy.from_env()

    assert policy.low_confidence_normal_threshold == 0.81
    assert policy.scan_conflict_threshold == 0.71
    assert policy.svm_conflict_threshold == 0.91
    assert policy.smb_conflict_threshold == 0.72
