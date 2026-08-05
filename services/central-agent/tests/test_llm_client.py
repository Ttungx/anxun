import json

from app.llm_client import ExternalLLMClient, validate_llm_egress_payload


def test_parse_content_accepts_fenced_json_object():
    client = ExternalLLMClient()

    parsed = client._parse_content(
        '```json\n'
        '{"summary":"network risk is high","findings":["dns"],'
        '"recommended_actions":["isolate host"],"confidence_notes":"structured"}'
        '\n```'
    )

    assert parsed == {
        "summary": "network risk is high",
        "findings": ["dns"],
        "recommended_actions": ["isolate host"],
        "confidence_notes": "structured",
    }


import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from app.llm_client import ChatResult, ToolCall, ToolCallFunction


class TestExternalLLMChatWithTools(unittest.TestCase):
    def _client(self):
        client = ExternalLLMClient()
        client.base_url = "https://api.example.com/v1"
        client.api_key = "sk-test"
        client.model = "gpt-4o-mini"
        return client

    def test_chat_sends_tools_in_payload(self):
        client = self._client()
        captured = {}

        async def fake_post(url, payload):
            captured["url"] = url
            captured["payload"] = payload
            return {"id": "r1", "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "done"}}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            asyncio.run(client.chat(
                messages=[{"role": "user", "content": "hi"}],
                tools=[{"type": "function", "function": {"name": "x"}}],
            ))
        self.assertIn("tools", captured["payload"])
        self.assertEqual(captured["payload"]["model"], "gpt-4o-mini")
        self.assertEqual(captured["payload"]["messages"], [{"role": "user", "content": "hi"}])
        self.assertEqual(
            captured["payload"]["tools"],
            [{"type": "function", "function": {"name": "x"}}],
        )
        self.assertEqual(captured["url"], "https://api.example.com/v1/chat/completions")

    def test_chat_returns_tool_calls_when_present(self):
        client = self._client()

        async def fake_post(url, payload):
            return {"id": "r1", "model": "gpt-4o-mini", "choices": [{"message": {
                "content": None,
                "tool_calls": [{"id": "c1", "type": "function",
                                "function": {"name": "get_flow_intel", "arguments": "{}"}}],
            }}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(resp.content, None)
        self.assertIsNotNone(resp.tool_calls)
        self.assertEqual(len(resp.tool_calls), 1)
        self.assertEqual(resp.tool_calls[0].function.name, "get_flow_intel")
        self.assertEqual(resp.tool_calls[0].function.arguments, "{}")
        self.assertEqual(resp.model, "gpt-4o-mini")
        self.assertEqual(resp.provider_response_id, "r1")

    def test_chat_returns_content_when_no_tools(self):
        client = self._client()

        async def fake_post(url, payload):
            return {"id": "r1", "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "all clear"}}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(resp.content, "all clear")
        self.assertIsNone(resp.tool_calls)

    def test_chat_normalizes_list_content_to_string(self):
        client = self._client()

        async def fake_post(url, payload):
            return {"id": "r1", "model": "gpt-4o-mini", "choices": [{"message": {
                "content": [{"type": "text", "text": "part-1"}, {"type": "text", "text": "part-2"}],
            }}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(resp.content, "part-1part-2")

    def test_chat_includes_raw_message_for_replay(self):
        client = self._client()
        raw_msg = {"role": "assistant", "content": "ok", "tool_calls": []}

        async def fake_post(url, payload):
            return {"id": "r1", "model": "gpt-4o-mini", "choices": [{"message": raw_msg}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(resp.raw_message, raw_msg)

    def test_chat_raises_when_not_configured(self):
        from fastapi import HTTPException
        client = ExternalLLMClient()  # no env -> base_url/api_key empty
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(ctx.exception.detail["error_code"], "EXTERNAL_LLM_NOT_CONFIGURED")

    def test_chat_omits_tools_key_when_none(self):
        client = self._client()
        captured = {}

        async def fake_post(url, payload):
            captured["payload"] = payload
            return {"id": "r1", "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "done"}}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            asyncio.run(client.chat(messages=[{"role": "user", "content": "hi"}], tools=None))
        self.assertNotIn("tools", captured["payload"])

    def test_chat_omits_tools_key_when_empty_list(self):
        client = self._client()
        captured = {}

        async def fake_post(url, payload):
            captured["payload"] = payload
            return {"id": "r1", "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "done"}}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            asyncio.run(client.chat(messages=[{"role": "user", "content": "hi"}], tools=[]))
        self.assertNotIn("tools", captured["payload"])

    def test_chat_tolerates_malformed_tool_calls_and_empty_choices(self):
        client = self._client()

        async def fake_post(url, payload):
            # Empty choices first call, then malformed tool_calls on the second.
            return {"id": "r2", "model": "gpt-4o-mini", "choices": []}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertIsNone(resp.content)
        self.assertIsNone(resp.tool_calls)
        self.assertEqual(resp.raw_message, {})

    def test_chat_skips_non_dict_tool_call_entries(self):
        client = self._client()

        async def fake_post(url, payload):
            return {"id": "r3", "model": "gpt-4o-mini", "choices": [{"message": {
                "content": None,
                "tool_calls": [
                    None,
                    "not-a-dict",
                    {"id": "c1", "type": "function", "function": {"name": "ok", "arguments": "{}"}},
                ],
            }}]}

        with patch.object(client, "_post", new=AsyncMock(side_effect=fake_post)):
            resp = asyncio.run(client.chat(messages=[], tools=[]))
        self.assertIsNotNone(resp.tool_calls)
        self.assertEqual(len(resp.tool_calls), 1)
        self.assertEqual(resp.tool_calls[0].function.name, "ok")

    def test_chat_propagates_unavailable_from_post(self):
        from fastapi import HTTPException
        client = self._client()
        with patch.object(client, "_post", new=AsyncMock(side_effect=HTTPException(
            status_code=503,
            detail={"error_code": "EXTERNAL_LLM_UNAVAILABLE", "message": "down"},
        ))):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(client.chat(messages=[], tools=[]))
        self.assertEqual(ctx.exception.status_code, 503)

    def test_egress_accepts_structured_json_message_content(self):
        validate_llm_egress_payload(
            {
                "model": "synthetic-model",
                "temperature": 0.1,
                "messages": [
                    {
                        "role": "user",
                        "content": json.dumps(
                            {"summary": {"label": "Suspicious"}}
                        ),
                    }
                ],
            }
        )

    def test_egress_rejects_unknown_top_level_field(self):
        with self.assertRaises(ValueError):
            validate_llm_egress_payload(
                {
                    "model": "synthetic-model",
                    "messages": [{"role": "user", "content": "status"}],
                    "debug": "must not leave central",
                }
            )

    def test_egress_rejects_unknown_message_field(self):
        with self.assertRaises(ValueError):
            validate_llm_egress_payload(
                {
                    "model": "synthetic-model",
                    "messages": [
                        {
                            "role": "user",
                            "content": "status",
                            "private_context": "must not leave central",
                        }
                    ],
                }
            )

    def test_egress_rejects_nested_raw_field(self):
        with self.assertRaises(ValueError):
            validate_llm_egress_payload(
                {
                    "model": "synthetic-model",
                    "messages": [
                        {
                            "role": "user",
                            "content": json.dumps(
                                {"evidence": {"packet_hex": "synthetic-marker-only"}}
                            ),
                        }
                    ],
                }
            )

    def test_egress_rejects_message_and_total_size_limits(self):
        oversized_message = {
            "model": "synthetic-model",
            "messages": [{"role": "user", "content": "x" * 17}],
        }
        with self.assertRaises(ValueError):
            validate_llm_egress_payload(
                oversized_message,
                max_egress_bytes=4096,
                max_message_bytes=16,
            )

        oversized_payload = {
            "model": "synthetic-model",
            "messages": [{"role": "user", "content": "x" * 40}],
        }
        with self.assertRaises(ValueError):
            validate_llm_egress_payload(
                oversized_payload,
                max_egress_bytes=32,
                max_message_bytes=1024,
            )

    def test_post_maps_egress_rejection_to_413_before_network(self):
        from fastapi import HTTPException

        client = self._client()
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(
                client._post(
                    "https://api.example.com/v1/chat/completions",
                    {
                        "model": "synthetic-model",
                        "messages": [{"role": "user", "content": "status"}],
                        "debug": "not allowed",
                    },
                )
            )
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertEqual(
            ctx.exception.detail["error_code"],
            "EXTERNAL_LLM_EGRESS_REJECTED",
        )


if __name__ == "__main__":
    unittest.main()
