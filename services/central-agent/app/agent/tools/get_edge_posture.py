from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool


class GetEdgePostureParams(BaseModel):
    edge_id: str = Field(..., min_length=1)
    window_hours: int = Field(default=1, gt=0)

    @field_validator("edge_id")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class GetEdgePosture(BaseTool):
    name = "get_edge_posture"
    description = (
        "Get an edge's recent observation posture: report count, label distribution, "
        "and anomaly rate within a time window. Useful to gauge whether an edge is "
        "currently under active attack or seeing a burst of anomalies."
    )
    params_model = GetEdgePostureParams

    async def execute_validated(self, edge_id: str, window_hours: int = 1) -> dict[str, Any]:
        return self.deps.get_edge_posture(edge_id, window_hours=window_hours)
