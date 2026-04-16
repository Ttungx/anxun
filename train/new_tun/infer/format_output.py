from __future__ import annotations


def normalize_result(
    *,
    task_code: str,
    task_name: str,
    abnormal_type: str,
    confidence: float,
    evidence: list[str],
    summary: str,
    next_action: str,
) -> dict[str, object]:
    abnormal = abnormal_type.lower() not in {"benign", "normal", "unknown"}
    risk_level = "high" if confidence >= 0.8 else "medium" if confidence >= 0.5 else "low"
    return {
        "is_abnormal": abnormal,
        "task_code": task_code,
        "task_name": task_name,
        "abnormal_type": abnormal_type,
        "benign_or_malicious": "malicious" if abnormal else "benign",
        "confidence": confidence,
        "risk_level": risk_level,
        "evidence": evidence,
        "summary": summary,
        "next_action": next_action,
    }
