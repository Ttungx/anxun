from __future__ import annotations

from typing import Any, Iterable

from .tools.base import BaseTool


class ToolRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, type[BaseTool]] = {}

    def register(self, tool_cls: type[BaseTool]) -> None:
        self._factories[tool_cls.name] = tool_cls

    def get(self, name: str, deps: Any = None) -> BaseTool | None:
        cls = self._factories.get(name)
        return cls(deps) if cls else None

    def schemas_for(self, allowed_names: Iterable[str]) -> list[dict[str, Any]]:
        allowed = set(allowed_names)
        return [
            cls(deps=None).to_openai_schema()
            for name, cls in self._factories.items()
            if name in allowed
        ]
