from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from .base import BaseTool


class GetCorrelationParams(BaseModel):
    case_id: str


class GetCorrelation(BaseTool):
    name = "get_correlation"
    description = (
        "Get cross-edge correlation signals within a case: shared identities, shared IoCs, "
        "overlapping time windows. Surfaces what multiple edges observed about the same case."
    )
    params_model = GetCorrelationParams

    async def execute_validated(self, case_id: str) -> dict[str, Any]:
        return self.deps.build_correlation_summary(case_id)
