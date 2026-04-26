from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class GuardrailPolicy:
    low_confidence_normal_threshold: float = 0.8
    scan_conflict_threshold: float = 0.7
    svm_conflict_threshold: float = 0.9
    smb_conflict_threshold: float = 0.7

    @classmethod
    def from_env(cls) -> "GuardrailPolicy":
        return cls(
            low_confidence_normal_threshold=float(
                os.environ.get("GUARDRAIL_LOW_CONFIDENCE_NORMAL_THRESHOLD", "0.8")
            ),
            scan_conflict_threshold=float(
                os.environ.get("GUARDRAIL_SCAN_CONFLICT_THRESHOLD", "0.7")
            ),
            svm_conflict_threshold=float(
                os.environ.get("GUARDRAIL_SVM_CONFLICT_THRESHOLD", "0.9")
            ),
            smb_conflict_threshold=float(
                os.environ.get("GUARDRAIL_SMB_CONFLICT_THRESHOLD", "0.7")
            ),
        )
