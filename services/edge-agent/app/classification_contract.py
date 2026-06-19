"""
探微 (Tanwei) - Edge Classification Contract

Strict JSON-based LLM classification contract for edge-side traffic analysis.
Replaces free-text keyword parsing with a structured prompt + parse pipeline
that produces stable field names for downstream guardrail and incident aggregation.

Key fields exposed to downstream consumers:
- llm_raw_label:   the label the LLM returned (before any guardrail override)
- llm_confidence:  float 0.0-1.0 from the LLM response
- final_label:     after contract enforcement, before guardrail (same as label for ok parse)
- final_reason:    rationale string
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

# Whitelist of allowed classification labels.
# Any label not in this set is treated as invalid and downgraded to Suspicious.
ALLOWED_LABELS: frozenset[str] = frozenset(
    {"Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal"}
)
LABEL_ALIASES: dict[str, str] = {
    "malware": "Malware",
    "mailware": "Malware",
    "botnet": "Malware",
    "exploit": "Exploit",
    "c2": "C2",
    "c&c": "C2",
    "scan": "Scan",
    "ddos": "DDoS",
    "suspicious": "Suspicious",
    "other": "Suspicious",
    "normal": "Normal",
}


@dataclass
class ClassificationParseResult:
    """Structured result from parsing an LLM classification response.

    Downstream consumers (guardrail, incident aggregator, report mapper)
    should read these fields instead of doing keyword scanning.

    Attributes:
        label:             The parsed/normalised label (always a member of ALLOWED_LABELS
                           or "Suspicious" on failure).
        confidence:        Float 0.0-1.0 from LLM, or None when unavailable.
        rationale:         Human-readable explanation from the LLM or a fallback string.
        evidence_signals:  List of signal strings the LLM cited.
        parse_status:      One of "ok", "parse_failed", "invalid_label", "parse_incomplete".
        raw_response:      Truncated raw LLM output for debugging (max 300 chars).
        guardrail_candidate: True when downstream guardrails should inspect this result
                             (Normal labels and any parse failure).
    """

    label: str
    confidence: float | None
    rationale: str
    evidence_signals: list[str] = field(default_factory=list)
    parse_status: str = "ok"
    raw_response: str = ""
    guardrail_candidate: bool = False

    # ----- convenience properties for downstream field mapping -----

    @property
    def llm_raw_label(self) -> str:
        """The raw label from the LLM, identical to self.label for 'ok' parses,
        or 'Suspicious' when parsing failed (guardrail may still override final_label)."""
        return self.label

    @property
    def llm_confidence(self) -> float | None:
        """Confidence as reported by the LLM."""
        return self.confidence

    @property
    def final_label(self) -> str:
        """The label after contract enforcement but *before* guardrail adjustment.

        For a successful parse this equals self.label.
        For a failed parse this is always 'Suspicious'.

        Guardrails may override this to produce their own final_label downstream.
        """
        return self.label

    @property
    def final_reason(self) -> str:
        """The rationale string, suitable for display or incident creation."""
        return self.rationale


def build_classification_prompt(*, flow_text: str, five_tuple: dict) -> str:
    """Build a JSON-only classification prompt for the LLM.

    The prompt instructs the LLM to return a single JSON object with
    keys: label, confidence, rationale, evidence_signals.
    """
    return (
        "You are a network traffic classifier. Return JSON only. "
        'Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"].\n'
        'If you are not confident enough to return "Normal", prefer "Suspicious".\n'
        'Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}\n'
        'Always include evidence_signals as a JSON array, even when it is empty.\n'
        f"Five-tuple: {json.dumps(five_tuple, ensure_ascii=False)}\n"
        f"Flow text: {flow_text}"
    )


def normalize_classification_label(label: str) -> str | None:
    normalized_label = str(label).strip()
    if not normalized_label:
        return None

    if normalized_label in ALLOWED_LABELS:
        return normalized_label

    return LABEL_ALIASES.get(normalized_label.lower())


def parse_classification_response(response: str) -> ClassificationParseResult:
    """Parse an LLM response string into a ClassificationParseResult.

    Failure modes:
    - Non-JSON output    → parse_failed,  label=Suspicious, guardrail_candidate=True
    - Invalid label      → invalid_label, label=Suspicious, guardrail_candidate=True
    - Missing label key  → invalid_label, label=Suspicious, guardrail_candidate=True

    On success:
    - label from the whitelist
    - Normal → guardrail_candidate=True (guardrails should double-check Normal calls)
    - Any other label → guardrail_candidate=False
    """
    # --- try JSON decode ---
    try:
        payload = json.loads(response)
    except (json.JSONDecodeError, TypeError):
        return ClassificationParseResult(
            label="Suspicious",
            confidence=None,
            rationale="LLM returned non-JSON output",
            parse_status="parse_failed",
            raw_response=response[:300],
            guardrail_candidate=True,
        )

    # --- validate label ---
    label = normalize_classification_label(str(payload.get("label", "")))
    if label not in ALLOWED_LABELS:
        return ClassificationParseResult(
            label="Suspicious",
            confidence=None,
            rationale="LLM returned an invalid label",
            parse_status="invalid_label",
            raw_response=response[:300],
            guardrail_candidate=True,
        )

    # --- successful parse ---
    confidence = None
    if payload.get("confidence") is not None:
        try:
            confidence = float(payload["confidence"])
        except (TypeError, ValueError):
            confidence = None

    rationale = str(payload.get("rationale", "")).strip()
    evidence_signals = [
        str(item)
        for item in payload.get("evidence_signals", [])
        if str(item).strip()
    ]

    return ClassificationParseResult(
        label=label,
        confidence=confidence,
        rationale=rationale,
        evidence_signals=evidence_signals,
        parse_status="ok",
        raw_response=response[:300],
        guardrail_candidate=(label == "Normal"),
    )
