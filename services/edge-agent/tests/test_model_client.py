import json
import sys
import unittest
from pathlib import Path

import httpx


SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.classification_model_client import ModelServiceError, OpenAICompatibleModelClient, SeqClsModelClient


class ModelClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_chat_client_posts_openai_messages(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"label":"Normal","confidence":0.9,"rationale":"ok","evidence_signals":[]}'
                            }
                        }
                    ]
                },
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key="secret",
                timeout_seconds=12.0,
                http_client=http_client,
            )

            content = await client.classify(
                system_prompt="Return JSON only.",
                user_prompt="Flow text here",
                adapter_name="",
                max_tokens=96,
            )

        self.assertIn('"label":"Normal"', content)

    async def test_chat_client_uses_adapter_name_as_request_model_when_present(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"label":"Scan","confidence":0.5,"rationale":"test","evidence_signals":[]}'
                            }
                        }
                    ]
                },
            )

        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=12.0,
                http_client=http_client,
            )
            await client.classify(
                system_prompt="Return JSON only.",
                user_prompt="Flow text here",
                adapter_name="traffic-mtd",
                max_tokens=96,
            )

        self.assertEqual(captured["body"]["model"], "traffic-mtd")
        self.assertEqual(captured["body"]["messages"][0]["role"], "system")
        self.assertEqual(captured["body"]["messages"][1]["role"], "user")

    async def test_chat_client_raises_model_service_error_on_timeout(self):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(httpx.TimeoutException("boom"))
            ),
            base_url="http://model",
        ) as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")

    async def test_chat_client_raises_invalid_format_when_message_content_missing(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"choices": [{"message": {}}]},
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertEqual(exc.exception.message, "Model service returned invalid response format")

    async def test_chat_client_raises_invalid_content_when_message_content_not_string(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"choices": [{"message": {"content": {"label": "Normal"}}}]},
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertEqual(exc.exception.message, "Model service returned invalid response content")

    async def test_chat_client_maps_connect_error_to_request_failed(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection dropped", request=request)

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="http://model",
        ) as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertEqual(exc.exception.message, "Model service request failed")

    async def test_chat_client_raises_invalid_format_when_response_body_not_json(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=b"not-json",
                headers={"content-type": "application/json"},
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                api_key=None,
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertEqual(exc.exception.message, "Model service returned invalid response format")


class SeqClsModelClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_posts_versioned_classify_request(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "schema_version": "tanwei-seqcls-prediction/v1",
                    "raw_label": "Gmail",
                    "score_value": 0.8,
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://seqcls") as http_client:
            client = SeqClsModelClient(base_url="http://seqcls", http_client=http_client)
            body = await client.classify(task_id="encrypted-malware-traffic/v1", observation={"ok": True})

        self.assertEqual(captured["path"], "/v1/classify")
        self.assertEqual(captured["body"]["schema_version"], "tanwei-seqcls-request/v1")
        self.assertEqual(body["raw_label"], "Gmail")

    async def test_timeout_is_typed_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.TimeoutException("timeout")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://seqcls") as http_client:
            client = SeqClsModelClient(base_url="http://seqcls", http_client=http_client)
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(task_id="encrypted-malware-traffic/v1", observation={})
        self.assertEqual(exc.exception.error_code, "SEQCLS_TIMEOUT")


if __name__ == "__main__":
    unittest.main()
