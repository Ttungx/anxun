from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool, ToolError


class GetFlowIntelParams(BaseModel):
    case_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)

    @field_validator("case_id", "event_id")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


# Deterministic interpretation rules: feature thresholds -> behavior labels.
# These are rules, not LLM-generated text, so results stay auditable and reproducible.
def _interpret_features(features: dict[str, float]) -> list[str]:
    signals: list[str] = []
    avg_iat = features.get("avg_inter_arrival", -1)
    high_port = features.get("high_port_ratio", 0)
    packet_rate = features.get("packet_rate", -1)
    tcp_ratio = features.get("tcp_ratio", 0)
    if avg_iat != -1 and avg_iat < 0.5 and high_port > 0.5:
        signals.append("Low inter-arrival + high-port ratio: consistent with C2 beaconing")
    if packet_rate > 30 and tcp_ratio > 0.8:
        signals.append("High packet rate over TCP: possible flooding or scanning")
    return signals


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


class GetFlowIntel(BaseTool):
    name = "get_flow_intel"
    description = (
        "Read and interpret the structured intelligence (five-tuple, features, edge label, "
        "tokens) for a specific event. Translates raw feature vectors into a traffic behavior "
        "profile. Call this first to understand what the edge observed before reasoning."
    )
    params_model = GetFlowIntelParams

    async def execute_validated(self, case_id: str, event_id: str) -> dict[str, Any]:
        events = self.deps.list_case_events(case_id)
        target = next((e for e in events if e.get("event_id") == event_id), None)
        if not target:
            raise ToolError(f"event {event_id} not found in case {case_id}")

        payload = _as_dict(target.get("event", {}))
        assessment = _as_dict(payload.get("edge_assessment", {}))
        flow_summary = _as_dict(payload.get("flow_summary", {}))
        lightweight = _as_dict(payload.get("lightweight_evidence", {}))
        retrieval = _as_dict(payload.get("retrieval_handle", {}))

        features = lightweight.get("statistical_features")
        if not isinstance(features, dict):
            features = lightweight.get("features")
        feature_interp = _interpret_features(features) if isinstance(features, dict) else []

        five_tuple = {
            "src_ip": flow_summary.get("src_ip"),
            "dst_ip": flow_summary.get("dst_ip"),
            "src_port": flow_summary.get("src_port"),
            "dst_port": flow_summary.get("dst_port"),
            "protocol": flow_summary.get("protocol"),
        }

        return {
            "edge_label": assessment.get("edge_label", "Unknown"),
            "edge_confidence": assessment.get("edge_confidence"),
            "five_tuple": five_tuple,
            "flow_summary": flow_summary,
            "feature_interpretation": feature_interp,
            "token_excerpt": lightweight.get("key_tokens", []),
            "evidence_levels_available": retrieval.get("available_levels", []),
        }
