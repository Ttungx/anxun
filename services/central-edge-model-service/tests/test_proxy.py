import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx


SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app import main


class ProxyTests(unittest.TestCase):
    def _get(self, path: str, **kwargs) -> httpx.Response:
        async def _send() -> httpx.Response:
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.get(path, **kwargs)

        return asyncio.run(_send())

    def _post(self, path: str, **kwargs) -> httpx.Response:
        async def _send() -> httpx.Response:
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.post(path, **kwargs)

        return asyncio.run(_send())

    def test_health_reports_upstream_ready(self):
        with patch.object(main, "_is_vllm_ready", AsyncMock(return_value=True)):
            response = self._get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertTrue(response.json()["upstream_ready"])

    def test_post_to_vllm_disables_ambient_proxy_env_by_default(self):
        request = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
        response = httpx.Response(200, request=request, json={"ok": True})
        client = AsyncMock()
        client.post.return_value = response
        context_manager = AsyncMock()
        context_manager.__aenter__.return_value = client

        with (
            patch.object(main.settings, "upstream_trust_env", False),
            patch.object(main.httpx, "AsyncClient", return_value=context_manager) as mocked_client,
        ):
            result = asyncio.run(main._post_to_vllm({"model": "qwen3.5-0.8b"}))

        self.assertEqual(result, {"ok": True})
        mocked_client.assert_called_once_with(
            timeout=main.settings.upstream_timeout_seconds,
            trust_env=False,
            verify=True,
        )

    def test_is_vllm_ready_disables_ambient_proxy_env_by_default(self):
        request = httpx.Request("GET", "http://127.0.0.1:8000/health")
        response = httpx.Response(200, request=request)
        client = AsyncMock()
        client.get.return_value = response
        context_manager = AsyncMock()
        context_manager.__aenter__.return_value = client

        with (
            patch.object(main.settings, "upstream_trust_env", False),
            patch.object(main.httpx, "AsyncClient", return_value=context_manager) as mocked_client,
        ):
            ready = asyncio.run(main._is_vllm_ready())

        self.assertTrue(ready)
        mocked_client.assert_called_once_with(
            timeout=min(main.settings.upstream_timeout_seconds, 5.0),
            trust_env=False,
            verify=True,
        )

    def test_build_upstream_verify_uses_ssl_cert_env_without_trusting_proxy_env(self):
        verify_context = object()

        with (
            patch.dict(
                os.environ,
                {
                    "SSL_CERT_FILE": "/tmp/local-smoke-ca.pem",
                    "SSL_CERT_DIR": "/tmp/local-smoke-ca.d",
                },
                clear=False,
            ),
            patch("ssl.create_default_context", return_value=verify_context) as mocked_context,
        ):
            verify = main._build_upstream_verify()

        self.assertIs(verify, verify_context)
        mocked_context.assert_called_once_with(
            cafile="/tmp/local-smoke-ca.pem",
            capath="/tmp/local-smoke-ca.d",
        )

    def test_health_reports_starting_when_upstream_is_not_ready(self):
        with patch.object(main, "_is_vllm_ready", AsyncMock(return_value=False)):
            response = self._get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "starting")
        self.assertFalse(response.json()["upstream_ready"])

    def test_chat_completions_proxies_to_vllm_and_returns_payload(self):
        forwarded = {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "model": "qwen3.5-0.8b",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "{}"}}],
        }

        with patch.object(main, "_post_to_vllm", AsyncMock(return_value=forwarded)) as mocked:
            response = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                    "max_tokens": 32,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), forwarded)
        mocked.assert_awaited_once()
        await_args = mocked.await_args
        if await_args is None:
            self.fail("_post_to_vllm was not awaited")
        self.assertEqual(
            await_args.args[0]["model"],
            "qwen3.5-0.8b",
        )

    def test_chat_completions_injects_default_adapter_when_enabled(self):
        forwarded = {"choices": [{"message": {"content": "{}"}}]}

        with (
            patch.object(main.settings, "enable_adapters", True),
            patch.object(main.settings, "default_adapter", "edge-traffic-v1"),
            patch.object(main.settings, "default_adapter_path", "/models/adapter/edge-traffic-v1"),
            patch.object(main.settings, "model_name", "qwen3.5-0.8b"),
            patch.object(main, "_post_to_vllm", AsyncMock(return_value=forwarded)) as mocked,
        ):
            response = self._post(
                "/v1/chat/completions",
                json={"messages": [{"role": "user", "content": "hello"}]},
            )

        self.assertEqual(response.status_code, 200)
        await_args = mocked.await_args
        if await_args is None:
            self.fail("_post_to_vllm was not awaited")
        forwarded_payload = await_args.args[0]
        self.assertEqual(forwarded_payload["model"], "edge-traffic-v1")

    def test_chat_completions_rewrites_base_model_to_default_adapter_when_enabled(self):
        forwarded = {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "model": "edge-adapter",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "{}"}}],
        }

        with (
            patch.object(main.settings, "enable_adapters", True),
            patch.object(main.settings, "default_adapter", "edge-adapter"),
            patch.object(main.settings, "default_adapter_path", "/models/adapter/edge-adapter"),
            patch.object(main.settings, "model_name", "qwen3.5-0.8b"),
            patch.object(main, "_post_to_vllm", AsyncMock(return_value=forwarded)) as mocked,
        ):
            response = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(response.status_code, 200)
        await_args = mocked.await_args
        if await_args is None:
            self.fail("_post_to_vllm was not awaited")
        self.assertEqual(await_args.args[0]["model"], "edge-adapter")

    def test_chat_completions_rejects_non_object_json_body(self):
        response = self._post(
            "/v1/chat/completions",
            json=[{"role": "user", "content": "hello"}],
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Request body must be a JSON object")

    def test_chat_completions_defaults_to_base_model_when_adapter_path_missing(self):
        forwarded = {"choices": [{"message": {"content": "{}"}}]}

        with (
            patch.object(main.settings, "enable_adapters", True),
            patch.object(main.settings, "default_adapter", "edge-traffic-v1"),
            patch.object(main.settings, "default_adapter_path", ""),
            patch.object(main.settings, "model_name", "qwen3.5-0.8b"),
            patch.object(main, "_post_to_vllm", AsyncMock(return_value=forwarded)) as mocked,
        ):
            response = self._post(
                "/v1/chat/completions",
                json={"messages": [{"role": "user", "content": "hello"}]},
            )

        self.assertEqual(response.status_code, 200)
        await_args = mocked.await_args
        if await_args is None:
            self.fail("_post_to_vllm was not awaited")
        forwarded_payload = await_args.args[0]
        self.assertEqual(forwarded_payload["model"], "qwen3.5-0.8b")

    def test_chat_completions_defaults_to_base_model_when_model_missing(self):
        forwarded = {"choices": [{"message": {"content": "{}"}}]}

        with (
            patch.object(main.settings, "enable_adapters", False),
            patch.object(main.settings, "model_name", "qwen3.5-0.8b"),
            patch.object(main, "_post_to_vllm", AsyncMock(return_value=forwarded)) as mocked,
        ):
            response = self._post(
                "/v1/chat/completions",
                json={"messages": [{"role": "user", "content": "hello"}]},
            )

        self.assertEqual(response.status_code, 200)
        await_args = mocked.await_args
        if await_args is None:
            self.fail("_post_to_vllm was not awaited")
        forwarded_payload = await_args.args[0]
        self.assertEqual(forwarded_payload["model"], "qwen3.5-0.8b")

    def test_chat_completions_rejects_wrong_bearer_when_api_key_configured(self):
        with patch.object(main.settings, "api_key", "secret-key"):
            response = self._post(
                "/v1/chat/completions",
                headers={"Authorization": "Bearer wrong"},
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(response.status_code, 401)

    def test_chat_completions_rejects_invalid_json_body(self):
        response = self._post(
            "/v1/chat/completions",
            content=b"{not-json",
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Invalid JSON request body")

    def test_chat_completions_rejects_invalid_utf8_json_body(self):
        response = self._post(
            "/v1/chat/completions",
            content=b"\x80",
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Invalid JSON request body")

    def test_chat_completions_maps_upstream_timeout_to_503(self):
        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(side_effect=httpx.TimeoutException("boom")),
        ):
            response = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "vLLM upstream unavailable")

    def test_chat_completions_maps_upstream_http_error_to_503(self):
        request = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
        response = httpx.Response(500, request=request)

        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "boom",
                    request=request,
                    response=response,
                )
            ),
        ):
            result = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.json()["detail"], "vLLM upstream unavailable")

    def test_chat_completions_maps_upstream_value_error_to_503(self):
        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(side_effect=ValueError("bad upstream json")),
        ):
            result = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.json()["detail"], "vLLM upstream unavailable")

    def test_chat_completions_maps_upstream_http_400_to_400(self):
        request = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
        response = httpx.Response(400, request=request)

        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "bad request",
                    request=request,
                    response=response,
                )
            ),
        ):
            result = self._post(
                "/v1/chat/completions",
                json={
                    "model": "qwen3.5-0.8b",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(result.status_code, 400)
        self.assertEqual(result.json()["detail"], "vLLM upstream rejected request")
