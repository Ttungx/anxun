"""
探微 (Tanwei) - Edge Classification Guardrails

Conservative override layer that prevents obviously risky traffic from
collapsing into a Normal label.  The guardrail is intentionally minimal:
it only overrides when multiple high-confidence signals contradict the
LLM's Normal call.

Rules (first batch):
- dst_port 445 + packet_count >= 3 + SVM anomaly + LLM Normal → Suspicious
- Port-scan pattern (many dst_ports in short window) → Suspicious
- SVM high anomaly + LLM Normal with low confidence → Suspicious
"""

from __future__ import annotations

from app.classification_guardrail_policy import GuardrailPolicy


def apply_guardrails(
    *,
    flow: dict,
    classification: dict,
    svm_confidence: float | None = None,
    policy: GuardrailPolicy | None = None,
) -> dict:
    """Apply conservative guardrail overrides to a classification result.

    Args:
        flow: Dict with at least ``five_tuple`` and ``flow_metadata``.
        classification: Dict with ``llm_raw_label``, ``llm_confidence``,
            ``final_label``, ``final_reason``, ``guardrail_candidate``,
            and ``evidence_signals``.
        svm_confidence: The SVM filter confidence (0.0-1.0) if available.
        policy: Optional threshold policy for Normal-label guardrails.

    Returns:
        A **new** dict (shallow copy) with potentially overridden
        ``final_label``, ``guardrail_adjusted``, and ``final_reason``.
        The original classification is never mutated.
    """
    policy = policy or GuardrailPolicy()

    result = dict(classification)
    result.setdefault("guardrail_adjusted", False)

    if not result.get("guardrail_candidate", False):
        return result

    five_tuple = flow.get("five_tuple") or {}
    flow_metadata = flow.get("flow_metadata") or {}

    dst_port = int(five_tuple.get("dst_port") or 0)
    packet_count = int(flow_metadata.get("packet_count") or 0)

    llm_raw_label = str(
        result.get("llm_raw_label") or result.get("final_label") or "Suspicious"
    )
    llm_confidence = result.get("llm_confidence")

    suspicious_smb = dst_port == 445 and packet_count >= 3
    low_confidence_normal = (
        llm_raw_label == "Normal"
        and (
            llm_confidence is None
            or llm_confidence < policy.low_confidence_normal_threshold
        )
    )

    if (
        suspicious_smb
        and low_confidence_normal
        and (svm_confidence or 0) >= policy.smb_conflict_threshold
    ):
        result["final_label"] = "Suspicious"
        result["guardrail_adjusted"] = True
        result["final_reason"] = "overruled_by_guardrail: smb_exploit_pattern"
        return result

    evidence_signals = result.get("evidence_signals") or []
    scan_signals = [
        signal
        for signal in evidence_signals
        if "scan" in signal.lower() or "port_scan" in signal.lower()
    ]
    if (
        scan_signals
        and llm_raw_label == "Normal"
        and (svm_confidence or 0) >= policy.scan_conflict_threshold
    ):
        result["final_label"] = "Suspicious"
        result["guardrail_adjusted"] = True
        result["final_reason"] = "overruled_by_guardrail: port_scan_pattern"
        return result

    if (
        llm_raw_label == "Normal"
        and low_confidence_normal
        and (svm_confidence or 0) >= policy.svm_conflict_threshold
    ):
        result["final_label"] = "Suspicious"
        result["guardrail_adjusted"] = True
        result["final_reason"] = "overruled_by_guardrail: svm_llm_conflict"
        return result

    return result
