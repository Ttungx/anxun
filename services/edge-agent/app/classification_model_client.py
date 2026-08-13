from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class ModelServiceError(Exception):
    error_code: str
    message: str

    def __str__(self) -> str:
        return self.message


class ClassificationModelClient:
    async def classify(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        adapter_name: str,
        max_tokens: int,
    ) -> str:
        raise NotImplementedError


@dataclass
class OpenAICompatibleModelClient:
    base_url: str
    model_name: str
    api_key: str | None = None
    timeout_seconds: float = 30.0
    http_client: httpx.AsyncClient | None = None

    async def classify(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        adapter_name: str,
        max_tokens: int,
    ) -> str:
        payload = {
            "model": adapter_name or self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        client = self.http_client or httpx.AsyncClient(timeout=self.timeout_seconds)
        owns_client = self.http_client is None

        try:
            response = await client.post(
                f"{self.base_url.rstrip('/')}/v1/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            try:
                response_data = response.json()
            except ValueError as exc:
                raise ModelServiceError(
                    error_code="MODEL_SERVICE_UNAVAILABLE",
                    message="Model service returned invalid response format",
                ) from exc
        except httpx.TimeoutException as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service timeout",
            ) from exc
        except httpx.ConnectError as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service request failed",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message=f"Model service request failed: {exc}",
            ) from exc
        finally:
            if owns_client:
                await client.aclose()

        return self._extract_content(response_data)

    @staticmethod
    def _extract_content(response_data: object) -> str:
        if not isinstance(response_data, dict):
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response format",
            )

        choices = response_data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response format",
            )

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response format",
            )

        message = first_choice.get("message")
        if not isinstance(message, dict) or "content" not in message:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response format",
            )

        content = message["content"]
        if not isinstance(content, str):
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response content",
            )

        return content


@dataclass
class SeqClsModelClient:
    base_url: str
    timeout_seconds: float = 30.0
    api_key: str | None = None
    http_client: httpx.AsyncClient | None = None

    async def classify(
        self,
        *,
        task_id: str,
        observation: dict[str, Any],
        request_id: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "schema_version": "tanwei-seqcls-request/v1",
            "task_id": task_id,
            "observation": observation,
        }
        if request_id:
            payload["request_id"] = request_id
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        client = self.http_client or httpx.AsyncClient(timeout=self.timeout_seconds)
        owns_client = self.http_client is None

        try:
            response = await client.post(
                f"{self.base_url.rstrip('/')}/v1/classify",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            body = response.json()
        except httpx.TimeoutException as exc:
            raise ModelServiceError(
                error_code="SEQCLS_TIMEOUT",
                message="SeqCls service timeout",
            ) from exc
        except httpx.ConnectError as exc:
            raise ModelServiceError(
                error_code="SEQCLS_UNAVAILABLE",
                message="SeqCls service request failed",
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ModelServiceError(
                error_code="SEQCLS_HTTP_ERROR",
                message=f"SeqCls service returned HTTP {exc.response.status_code}",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelServiceError(
                error_code="SEQCLS_UNAVAILABLE",
                message=f"SeqCls service request failed: {exc}",
            ) from exc
        except ValueError as exc:
            raise ModelServiceError(
                error_code="SEQCLS_INVALID_RESPONSE",
                message="SeqCls service returned invalid JSON",
            ) from exc
        finally:
            if owns_client:
                await client.aclose()

        if not isinstance(body, dict):
            raise ModelServiceError(
                error_code="SEQCLS_INVALID_RESPONSE",
                message="SeqCls service returned a non-object prediction",
            )
        return body
