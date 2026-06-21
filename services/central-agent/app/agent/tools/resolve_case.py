from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool


class ResolveCaseParams(BaseModel):
    case_id: str = Field(..., min_length=1)
    final_label: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0, le=1)
    reason: str = Field(..., min_length=1)

    @field_validator("case_id", "final_label", "reason")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class ResolveCase(BaseTool):
    name = "resolve_case"
    description = (
        "Resolve (close) a case with a final label, confidence, and reason. "
        "Adjudication-only: call once when you are confident in the verdict."
    )
    params_model = ResolveCaseParams

    async def execute_validated(
        self, case_id: str, final_label: str, confidence: float, reason: str
    ) -> dict[str, Any]:
        self.deps.resolve_case(
            case_id,
            final_label=final_label,
            final_confidence=confidence,
            resolution_reason=reason,
        )
        return {"case_id": case_id, "status": "resolved", "final_label": final_label}
