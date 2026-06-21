from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool


class GetCorrelationParams(BaseModel):
    case_id: str = Field(..., min_length=1)

    @field_validator("case_id")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class GetCorrelation(BaseTool):
    name = "get_correlation"
    description = (
        "Get cross-edge correlation signals within a case: shared identities, shared IoCs, "
        "overlapping time windows. Surfaces what multiple edges observed about the same case."
    )
    params_model = GetCorrelationParams

    async def execute_validated(self, case_id: str) -> dict[str, Any]:
        return self.deps.build_correlation_summary(case_id)
