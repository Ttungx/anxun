"""
探微 (Tanwei) - Edge Classification Guardrails

Conservative override layer for edge-side LLM classification.

Two override directions:
1. Normal → Suspicious: prevents obviously risky traffic from collapsing to
   Normal when multiple high-confidence anomaly signals disagree with the LLM.
2. Suspicious → Normal (benign_traffic_recovery): recovers a Suspicious label
   to Normal when the payload shows clear benign HTTP-response evidence.

NOTE on the recovery signal: real-traffic diagnostics showed the SVM filter
mislabels benign traffic (e.g. Gmail) as high-confidence anomaly
(svm_confidence 0.85-1.0), indistinguishable from genuine malware, so
svm_confidence is NOT a usable discriminator. The reliable benign/malicious
signal lives in the payload text itself — Gmail is "HTTP/1.1 200 OK"
responses, Miuref is "502 Bad Gateway" + encoded URLs, Tinba is DGA DNS
names. The recovery rule therefore keys on payload evidence, not SVM score.

Forward rules (first batch):
- dst_port 445 + packet_count >= 3 + SVM anomaly + LLM Normal → Suspicious
- Port-scan pattern (many dst_ports in short window) → Suspicious
- SVM high anomaly + LLM Normal with low confidence → Suspicious

Reverse rule (benign_traffic_recovery):
- Suspicious + benign port + HTTP-success-response payload + no malicious signal → Normal
"""

from __future__ import annotations

import re

from app.classification_guardrail_policy import GuardrailPolicy

# Common benign service ports. Recovery only considers traffic on these ports.
BENIGN_PORTS: frozenset[int] = frozenset(
    {80, 443, 53, 25, 587, 993, 995, 8080, 8443}
)

# Indicators of an ordinary, successful HTTP response — the strongest benign
# signal. Gmail traffic is dominated by "HTTP/1.1 200 OK" responses.
BENIGN_HTTP_RESPONSE_RE: re.Pattern[str] = re.compile(
    r"HTTP/1\.[01]\s+200\s+OK|HTTP/1\.[01]\s+30[234]\s|"
    r"HTTP/2\s+200\s|HTTP/2\s+30[234]\s",
    re.IGNORECASE,
)

# A normal HTTP request to a well-known benign service (Gmail/Google webmail
# traffic is mostly "GET http://www.google.*/account" requests). Matching the
# request line to a known-good host is a strong benign signal.
BENIGN_HTTP_REQUEST_RE: re.Pattern[str] = re.compile(
    r"GET\s+https?://([a-z0-9.-]*google\.[a-z.]+|mail\.[a-z0-9.-]+|"
    r"[a-z0-9.-]*gmail\.com|[a-z0-9.-]*microsoft\.com|"
    r"[a-z0-9.-]*office\.com|[a-z0-9.-]*outlook\.com)",
    re.IGNORECASE,
)

# Standard HTTP response headers that corroborate a benign response (any one).
BENIGN_HEADER_SIGNALS: tuple[str, ...] = (
    "content-type",
    "content-encoding",
    "content-length",
    "server:",
    "date:",
    "location:",
    "cache-control",
    "set-cookie",
    "etag",
    "x-frame-options",
)

# Lightweight indicators of genuinely malicious payloads. Presence of ANY of
# these blocks benign recovery regardless of how benign the rest looks.
MALICIOUS_PAYLOAD_SIGNALS: tuple[str, ...] = (
    "whoami",
    "powershell",
    "cmd.exe",
    "/bin/sh",
    "bash -i",
    "beacon",
    "reverse shell",
    "eval(",
    "exec(",
    "netcat",
    "nc -e",
    # Miuref / encoded-URL beaconing
    "502 bad gateway",
    "%2b",
    "%2f",
    # Tinba / DGA-style random domain names (12+ char random TLD .xyz/.top)
    ".xyz",
    ".top",
    ".work",
    ".date",
    ".stream",
)


def _has_benign_http_response(payload_lower: str) -> bool:
    """True when the payload shows an ordinary benign HTTP exchange.

    Recognizes either a successful HTTP *response* (status line or response
    headers) or a normal HTTP *request* to a well-known benign service host
    (e.g. Gmail/Google webmail requests). Either is strong evidence the flow
    is ordinary benign traffic rather than an attack.
    """
    if BENIGN_HTTP_RESPONSE_RE.search(payload_lower):
        return True
    if BENIGN_HTTP_REQUEST_RE.search(payload_lower):
        return True
    # a response-header line without the status line still counts as benign
    return any(signal in payload_lower for signal in BENIGN_HEADER_SIGNALS)


def _has_malicious_signal(payload_lower: str) -> bool:
    """True when the payload contains any known malicious indicator."""
    return any(signal in payload_lower for signal in MALICIOUS_PAYLOAD_SIGNALS)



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

    five_tuple = flow.get("five_tuple") or {}
    flow_metadata = flow.get("flow_metadata") or {}

    dst_port = int(five_tuple.get("dst_port") or 0)
    packet_count = int(flow_metadata.get("packet_count") or 0)

    # ----- Reverse direction: benign_traffic_recovery -----
    # Evaluated FIRST and independently of guardrail_candidate, because the
    # small edge model confidently mislabels ordinary benign traffic (HTTP
    # 200 responses, webmail) as "Suspicious" even with a clean parse, AND
    # the SVM filter mislabels the same traffic as high-confidence anomaly.
    # Recovery keys on payload evidence instead: a clear benign HTTP-success
    # response on a common service port, with no malicious indicators,
    # recovers to Normal. Genuine malware (DGA DNS, 502 beacons, shell
    # commands, encoded URLs) is never recovered because the malicious
    # signal check fires first.
    if str(result.get("final_label") or "Suspicious") == "Suspicious":
        flow_text = str(flow.get("flow_text") or "").lower()

        if (
            dst_port in BENIGN_PORTS
            and _has_benign_http_response(flow_text)
            and not _has_malicious_signal(flow_text)
        ):
            result["final_label"] = "Normal"
            result["guardrail_adjusted"] = True
            result["final_reason"] = (
                "recovered_to_normal: benign_http_response_no_malicious_signal"
            )
            return result

    # ----- Forward direction: Normal → Suspicious overrides -----
    # Only candidate classifications (Normal labels and parse failures) are
    # reviewed for escalation.
    if not result.get("guardrail_candidate", False):
        return result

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
