import unittest
from unittest.mock import AsyncMock
from pydantic import BaseModel

from app.agent.tools.base import BaseTool, ToolError


class AddParams(BaseModel):
    a: float
    b: float


class AddTool(BaseTool):
    name = "add"
    description = "Add two numbers"
    params_model = AddParams

    async def execute_validated(self, a: float, b: float) -> dict:
        return {"sum": a + b}


class TestBaseTool(unittest.TestCase):
    def test_execute_validates_params_and_returns_result(self):
        import asyncio
        tool = AddTool(deps=None)
        result = asyncio.run(tool.execute({"a": 1.5, "b": 2}))
        self.assertEqual(result, {"sum": 3.5})

    def test_execute_rejects_bad_params(self):
        import asyncio
        tool = AddTool(deps=None)
        with self.assertRaises(ToolError):
            asyncio.run(tool.execute({"a": "x", "b": 2}))

    def test_to_openai_schema_has_required_fields(self):
        schema = AddTool(deps=None).to_openai_schema()
        self.assertEqual(schema["type"], "function")
        self.assertEqual(schema["function"]["name"], "add")
        self.assertIn("a", schema["function"]["parameters"]["properties"])


if __name__ == "__main__":
    unittest.main()
