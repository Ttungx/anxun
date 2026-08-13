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
DEFAULT_CLASSIFICATION_PROMPT_TOKEN_BUDGET = 690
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


def estimate_classification_prompt_tokens(text: str) -> int:
    """Keep the lightweight runtime estimate available to training without heavy deps."""
    hex_chars = sum(1 for character in text if character in "0123456789abcdefABCDEF")
    return (hex_chars // 2) + ((len(text) - hex_chars) // 4)


def truncate_classification_prompt(text: str, max_token_length: int) -> tuple[str, bool]:
    """Apply the exact runtime prompt budget while preserving schema and evidence first."""
    estimated = estimate_classification_prompt_tokens(text)
    if estimated <= max_token_length:
        return text, False
    examples_marker = "\nExamples:\n"
    marker_index = text.find(examples_marker)
    if marker_index != -1:
        head = text[:marker_index]
        if estimate_classification_prompt_tokens(head) <= max_token_length:
            return head, True
        target_length = int(len(head) * (max_token_length / estimated) * 0.95)
        return head[:target_length], True
    target_length = int(len(text) * (max_token_length / estimated) * 0.95)
    return text[:target_length], True


def build_classification_prompt(*, flow_text: str, five_tuple: dict) -> str:
    """Build a JSON-only classification prompt for the LLM.

    The prompt is deliberately neutral about the Suspicious/Normal trade-off
    (it does NOT tell the model to "prefer Suspicious"), describes when Normal
    is appropriate, includes two few-shot examples to anchor the small model's
    output format and label behaviour, and constrains the rationale length so
    the response fits a 256-token budget without truncation.

    Layout note: the fixed instruction/schema block comes first, then the
    five-tuple and flow text (the actual evidence to classify), and the
    few-shot examples last. The tokenizer truncates from the end, so when a
    tight token limit forces a cut, the expendable examples are dropped while
    the schema and the traffic-under-analysis are preserved.
    """
    return (
        "You are a network traffic classifier. Return JSON only, no prose.\n"
        'Labels: "Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal".\n'
        'Use "Normal" for ordinary benign traffic (HTTP/HTTPS, webmail, DNS, '
        'clean TLS). Use "Malware"/"Exploit"/"C2"/"Scan"/"DDoS" for concrete '
        'malicious evidence. Use "Suspicious" only for genuinely ambiguous traffic. '
        "Do NOT default to Suspicious for ordinary requests.\n"
        "Keep rationale under 40 words.\n"
        'Schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}\n'
        'evidence_signals must be a JSON array (empty [] if none).\n'
        f"Five-tuple: {json.dumps(five_tuple, ensure_ascii=False)}\n"
        f"Flow text: {flow_text}\n"
        "Examples:\n"
        '{"label":"Normal","confidence":0.9,"rationale":"Standard HTTPS webmail request, no anomalies.","evidence_signals":[]}\n'
        '{"label":"Malware","confidence":0.85,"rationale":"Known C2 beacon domain with periodic short connections.","evidence_signals":["c2_domain","beaconing"]}'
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

    Uses a layered JSON-repair strategy (markdown fences, prose extraction,
    truncation repair) so that small-LLM outputs truncated by a tight
    ``max_tokens`` budget can still yield their label instead of collapsing
    to Suspicious.

    Failure modes:
    - Non-JSON output    → parse_failed,  label=Suspicious, guardrail_candidate=True
    - Invalid label      → invalid_label, label=Suspicious, guardrail_candidate=True
    - Missing label key  → invalid_label, label=Suspicious, guardrail_candidate=True

    On success:
    - label from the whitelist
    - Normal → guardrail_candidate=True (guardrails should double-check Normal calls)
    - Any other label → guardrail_candidate=False

    A label recovered from *truncated* JSON is reported as
    ``parse_status="parse_incomplete"`` (guardrail_candidate=True) so that
    downstream guardrails can still review the call.
    """
    # --- try JSON decode, with layered repair tolerance ---
    from app.json_repair import (
        extract_brace_span as _extract_brace_span,
        strip_markdown_fence as _strip_fence,
        try_loads as _try_loads,
        repair_truncated as _repair_truncated,
    )

    payload = None
    repaired = False

    # Stage A: direct parse (fast path) or lossless extraction (fence/prose).
    # Lossless extraction yields the *complete* JSON the model produced, just
    # cleaned of surrounding noise → counts as a clean "ok" parse.
    candidates_lossless = [response]
    fenced = _strip_fence(response)
    if fenced != response:
        candidates_lossless.append(fenced)
    span = _extract_brace_span(fenced)
    if span:
        candidates_lossless.append(span)
    for cand in candidates_lossless:
        if _try_loads(cand) is not None:
            try:
                payload = json.loads(cand)
                break
            except (json.JSONDecodeError, TypeError):
                pass

    # Stage B: lossy truncation repair — only when lossless extraction failed.
    # The recovered JSON is missing content (truncated), so it is flagged
    # parse_incomplete for guardrail review.
    if payload is None:
        repaired_source = span if span else fenced
        recovered = _repair_truncated(repaired_source)
        if recovered is not None:
            try:
                payload = json.loads(recovered)
                repaired = True
            except (json.JSONDecodeError, TypeError):
                payload = None

    if payload is None:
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

    # A truncated/repaired parse is flagged parse_incomplete so downstream
    # guardrails can review it; a clean parse is "ok".
    parse_status = "parse_incomplete" if repaired else "ok"
    # parse_incomplete is always a guardrail candidate regardless of label,
    # because the LLM never actually finished its reasoning.
    guardrail_candidate = repaired or (label == "Normal")

    return ClassificationParseResult(
        label=label,
        confidence=confidence,
        rationale=rationale,
        evidence_signals=evidence_signals,
        parse_status=parse_status,
        raw_response=response[:300],
        guardrail_candidate=guardrail_candidate,
    )
