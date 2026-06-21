from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool, ToolError


# Allowed retrieval levels. raw_window is intentionally NOT supported: the edge
# evidence_cache does not implement that level yet (known gap, see spec §5.3).
# Central must never see raw payload anyway; this tool only fetches richer
# STRUCTURED context from a specific edge.
ALLOWED_LEVELS = {"summary_plus", "evidence_plus", "correlated_flows"}


class FetchEdgeContextParams(BaseModel):
    edge_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    evidence_id: str = Field(..., min_length=1)
    level: str = Field("summary_plus", min_length=1)

    @field_validator("edge_id", "event_id", "evidence_id", "level")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class FetchEdgeContext(BaseTool):
    name = "fetch_edge_context"
    description = (
        "Pull additional structured context for a specific event from a specific edge. "
        "Bandwidth-costly: the edge must materialize and ship more intelligence on demand. "
        "Prefer the lowest sufficient level first (summary_plus) and escalate only when the "
        "already-ingested structured intelligence is insufficient. Use sparingly and work "
        "primarily from what has already been ingested."
    )
    params_model = FetchEdgeContextParams

    async def execute_validated(
        self, edge_id: str, event_id: str, evidence_id: str, level: str = "summary_plus"
    ) -> dict[str, Any]:
        if level not in ALLOWED_LEVELS:
            raise ToolError(
                f"Unsupported level {level!r}. Allowed: {sorted(ALLOWED_LEVELS)}"
            )
        return await self.deps.request_context(
            edge_id=edge_id, event_id=event_id, evidence_id=evidence_id, level=level
        )
