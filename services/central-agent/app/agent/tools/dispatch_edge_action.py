from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .base import BaseTool, ToolError


# Adjudication-only edge actions. Membership is enforced in execute_validated
# (raises ToolError) so callers get a clear error rather than forwarding an
# unknown action type to the edge.
ALLOWED_ACTION_TYPES = {"increase_observation", "track_entity"}


class DispatchEdgeActionParams(BaseModel):
    edge_id: str = Field(..., min_length=1)
    case_id: str = Field(..., min_length=1)
    action_type: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("edge_id", "case_id", "action_type", "event_id")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value


class DispatchEdgeAction(BaseTool):
    name = "dispatch_edge_action"
    description = (
        "Dispatch an action to an edge — `increase_observation` (watch the entity "
        "more closely) or `track_entity` (track a specific entity). Adjudication-only: "
        "only call when you decide an edge should observe an entity more closely "
        "based on confirmed evidence."
    )
    params_model = DispatchEdgeActionParams

    async def execute_validated(
        self,
        edge_id: str,
        case_id: str,
        action_type: str,
        event_id: str,
        payload: dict[str, Any] = None,
    ) -> dict[str, Any]:
        if payload is None:
            payload = {}
        if action_type not in ALLOWED_ACTION_TYPES:
            raise ToolError(
                f"Unsupported action_type {action_type!r}. Allowed: {sorted(ALLOWED_ACTION_TYPES)}"
            )
        return await self.deps.dispatch_action(
            edge_id=edge_id,
            case_id=case_id,
            action_type=action_type,
            event_id=event_id,
            payload=payload,
        )
