from __future__ import annotations

import os
import ssl
from json import JSONDecodeError
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import Settings, get_settings
from .openapi import build_health_payload

settings = get_settings()

app = FastAPI(title="Central Edge Model Service", version="1.0.0")


@app.get("/health")
async def health() -> dict[str, object]:
    return build_health_payload(settings, upstream_ready=await _is_vllm_ready())


def _verify_api_key(settings: Settings, authorization: str | None) -> None:
    if not settings.api_key:
        return

    expected = f"Bearer {settings.api_key}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="Unauthorized")


def _build_upstream_verify() -> bool | ssl.SSLContext:
    ssl_cert_file = os.getenv("SSL_CERT_FILE") or None
    ssl_cert_dir = os.getenv("SSL_CERT_DIR") or None
    if ssl_cert_file or ssl_cert_dir:
        return ssl.create_default_context(
            cafile=ssl_cert_file,
            capath=ssl_cert_dir,
        )
    return True


async def _post_to_vllm(payload: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(
        timeout=settings.upstream_timeout_seconds,
        trust_env=settings.upstream_trust_env,
        verify=_build_upstream_verify(),
    ) as client:
        response = await client.post(
            f"{settings.vllm_base_url.rstrip('/')}/v1/chat/completions",
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return response.json()


async def _is_vllm_ready() -> bool:
    timeout_seconds = min(settings.upstream_timeout_seconds, 5.0)
    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            trust_env=settings.upstream_trust_env,
            verify=_build_upstream_verify(),
        ) as client:
            response = await client.get(f"{settings.vllm_base_url.rstrip('/')}/health")
            response.raise_for_status()
    except httpx.HTTPError:
        return False
    return True


def _prepare_payload_for_upstream(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")
    forwarded = dict(payload)
    model = str(forwarded.get("model") or "").strip()
    if (
        settings.enable_adapters
        and settings.default_adapter
        and settings.default_adapter_path
        and (not model or model == settings.model_name)
    ):
        forwarded["model"] = settings.default_adapter
    elif not model:
        forwarded["model"] = settings.model_name
    return forwarded


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _verify_api_key(settings, authorization)
    try:
        payload = _prepare_payload_for_upstream(await request.json())
    except (JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON request body") from exc

    try:
        body = await _post_to_vllm(payload)
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if 400 <= status_code < 500:
            raise HTTPException(
                status_code=400,
                detail="vLLM upstream rejected request",
            ) from exc
        raise HTTPException(status_code=503, detail="vLLM upstream unavailable") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="vLLM upstream unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="vLLM upstream unavailable") from exc

    return JSONResponse(status_code=200, content=body)
