from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class AgentResult:
    """Outcome of one agent run, mapped to the three HTTP response contracts.

    `decision/final_label/confidence/reason` drive the review (adjudicate)
    response; `reason` is the chat (advise) reply; `analysis` drives the
    network-analysis (investigate) response. `reasoning_trace` is the structured
    decision chain persisted to timeline + correction records.
    """
    intent: str
    decision: str | None
    final_label: str | None
    confidence: float | None
    reason: str
    reasoning_trace: list[dict[str, Any]] = field(default_factory=list)
    analysis: dict[str, Any] = field(default_factory=dict)
    context_budget_used: int = 0
    iterations: int = 0
    degraded: bool = False
    # Provider metadata from the final LLM turn; surfaced in the analysis
    # HTTP contract. Defaults to None when no LLM call completed.
    model: str | None = None
    provider_response_id: str | None = None
    # Shadow-only Case Eval attachment. Never mapped into HTTP contracts.
    shadow_eval: dict[str, Any] | None = None


def to_review_response(result: AgentResult, *, case_id: str, context: dict[str, Any]) -> dict[str, Any]:
    """Map to the /api/v1/cases/{case_id}/review (CaseReviewResponse) contract."""
    return {
        "case_id": case_id,
        "decision": result.decision,
        "final_label": result.final_label,
        "final_confidence": result.confidence,
        "reason": result.reason,
        "context": context,
    }


def to_chat_response(result: AgentResult) -> dict[str, Any]:
    """Map to the /api/v1/chat (ChatResponse) contract."""
    return {
        "message_id": str(uuid4()),
        "reply": result.reason or "",
        "analysis": result.analysis or None,
        "timestamp": _now_iso(),
    }


def to_analysis_response(
    result: AgentResult,
    *,
    edge_ids: list[str],
    analyzed_report_count: int,
    scope: str = "network",
) -> dict[str, Any]:
    """Map to the /api/v1/network/analyze (AnalysisResponse) contract."""
    analysis = result.analysis if isinstance(result.analysis, dict) else {}
    return {
        "analysis_id": str(uuid4()),
        "scope": scope,
        "edge_ids": edge_ids,
        "analyzed_report_count": analyzed_report_count,
        "provider_response_id": result.provider_response_id,
        "model": result.model or analysis.get("model"),
        "analysis": {
            "summary": analysis.get("summary", ""),
            "findings": analysis.get("findings", []),
            "recommended_actions": analysis.get("recommended_actions", []),
            "confidence_notes": analysis.get("confidence_notes", ""),
        },
        "source_reports": [],
    }
