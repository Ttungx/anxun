from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ValidationError


class ToolError(Exception):
    """Tool parameter validation or execution failed."""


class BaseTool(ABC):
    name: str = ""
    description: str = ""
    params_model: type[BaseModel]

    def __init__(self, deps: Any) -> None:
        self.deps = deps

    async def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            params = self.params_model.model_validate(arguments)
        except ValidationError as exc:
            raise ToolError(f"Invalid params for {self.name}: {exc}") from exc
        return await self.execute_validated(**params.model_dump())

    @abstractmethod
    async def execute_validated(self, **kwargs: Any) -> dict[str, Any]: ...

    def to_openai_schema(self) -> dict[str, Any]:
        schema = self.params_model.model_json_schema()
        schema.setdefault("type", "object")
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }
