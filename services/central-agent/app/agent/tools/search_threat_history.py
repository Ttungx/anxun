from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool, ToolError


# Allowed cross-case query axes. Membership is enforced in execute_validated
# (raises ToolError) so callers get a clear error rather than a pydantic
# ValidationError, matching the FetchEdgeContext ALLOWED_LEVELS convention.
VALID_QUERY_TYPES = {"ioc", "entity", "label"}


class SearchThreatHistoryParams(BaseModel):
    query_type: str = Field(..., min_length=1)
    value: str = Field(..., min_length=1)
    time_window_hours: int | None = Field(default=None, gt=0)
    edge_ids: list[str] | None = None

    @field_validator("query_type", "value")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class SearchThreatHistory(BaseTool):
    name = "search_threat_history"
    description = (
        "Search across ALL historical cases (not just current) for matching IoCs, "
        "entities (IP/host), or labels. This is central's edge over any single edge — "
        "cross-case, cross-time correlation. Use to detect recurring threats or "
        "campaign-level patterns."
    )
    params_model = SearchThreatHistoryParams

    async def execute_validated(
        self,
        query_type: str,
        value: str,
        time_window_hours: int | None = None,
        edge_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        if query_type not in VALID_QUERY_TYPES:
            raise ToolError(
                f"Unsupported query_type {query_type!r}. Allowed: {sorted(VALID_QUERY_TYPES)}"
            )
        matches = self.deps.search_threat_history(
            query_type=query_type,
            value=value,
            time_window_hours=time_window_hours,
            edge_ids=edge_ids,
        )
        return {
            "query_type": query_type,
            "value": value,
            "matches": matches,
        }
