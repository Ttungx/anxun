from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from fastapi import HTTPException

SAFE_EDGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

# Transient failures that justify a retry. 4xx (other than below) are NOT
# retried — they represent client-side mistakes the caller must fix.
_RETRYABLE_NETWORK_EXC: tuple[type[Exception], ...] = (
    httpx.ConnectError,
    httpx.ReadTimeout,
    httpx.ConnectTimeout,
    httpx.RemoteProtocolError,
)


def _is_retryable_status(status_code: int) -> bool:
    # 5xx server errors are transient; 429 (Too Many Requests) too.
    return status_code >= 500 or status_code == 429


class EdgeClient:
    def __init__(
        self,
        timeout_seconds: float | None = None,
        edge_url_map: dict[str, str] | None = None,
        *,
        context_timeout: float | None = None,
        action_timeout: float | None = None,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # Backwards-compatible single timeout. When callers still pass
        # timeout_seconds (or EDGE_CLIENT_TIMEOUT_SECONDS), it seeds both tiers.
        legacy = timeout_seconds
        if legacy is None:
            legacy = float(os.getenv("EDGE_CLIENT_TIMEOUT_SECONDS", "10"))
        self.timeout_seconds = legacy
        self.context_timeout = (
            context_timeout
            if context_timeout is not None
            else float(os.getenv("EDGE_CONTEXT_TIMEOUT_SECONDS", str(legacy)))
        )
        self.action_timeout = (
            action_timeout
            if action_timeout is not None
            else float(os.getenv("EDGE_ACTION_TIMEOUT_SECONDS", str(legacy)))
        )
        self.max_retries = (
            max_retries
            if max_retries is not None
            else int(os.getenv("EDGE_MAX_RETRIES", "2"))
        )
        self.backoff_seconds = (
            backoff_seconds if backoff_seconds is not None else 0.5
        )
        # Optional transport injection (used by tests via httpx.MockTransport).
        # In production this stays None and httpx creates real connections.
        self._transport = transport
        self.edge_url_map = self._load_edge_url_map(edge_url_map)

    async def request_context(
        self,
        *,
        edge_id: str,
        event_id: str,
        evidence_id: str,
        level: str,
    ) -> dict[str, Any]:
        safe_edge_id = self._validate_edge_id(edge_id)
        safe_event_id = self._validate_token(event_id, field_name="event_id")
        safe_evidence_id = self._validate_token(evidence_id, field_name="evidence_id")
        safe_level = self._validate_token(level, field_name="level")
        base_url = self._require_base_url(safe_edge_id)

        context_url = f"{base_url}/api/v1/events/{quote(safe_event_id, safe='')}/context"
        try:
            body = await self._fetch_json(
                context_url,
                params={"evidence_id": safe_evidence_id, "level": safe_level},
                edge_id=safe_edge_id,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_CONTEXT_INVALID_RESPONSE",
                    "message": f"Edge `{safe_edge_id}` returned non-JSON context payload.",
                },
            ) from exc

        if not isinstance(body, dict):
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_CONTEXT_INVALID_RESPONSE",
                    "message": f"Edge `{safe_edge_id}` returned an invalid context document.",
                },
            )
        return body

    async def dispatch_action(
        self,
        *,
        edge_id: str,
        action_type: str,
        case_id: str,
        event_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        safe_edge_id = self._validate_edge_id(edge_id)
        safe_action_type = self._validate_token(action_type, field_name="action_type")
        safe_case_id = self._validate_token(case_id, field_name="case_id")
        safe_event_id = self._validate_token(event_id, field_name="event_id")
        base_url = self._require_base_url(safe_edge_id)

        body = dict(payload or {})
        # Validated fields must take precedence over any caller-supplied
        # payload keys — otherwise an LLM-controlled payload could silently
        # override action_type/case_id/event_id and bypass allowlist checks.
        body["action_type"] = safe_action_type
        body["case_id"] = safe_case_id
        body["event_id"] = safe_event_id
        try:
            response = await self._post_json(
                f"{base_url}/api/v1/actions",
                json_body=body,
                edge_id=safe_edge_id,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_ACTION_INVALID_RESPONSE",
                    "message": f"Edge `{safe_edge_id}` returned non-JSON action payload.",
                },
            ) from exc

        if not isinstance(response, dict):
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_ACTION_INVALID_RESPONSE",
                    "message": f"Edge `{safe_edge_id}` returned an invalid action response.",
                },
            )
        return response

    async def _fetch_json(
        self,
        url: str,
        *,
        params: dict[str, str],
        edge_id: str,
    ) -> Any:
        try:
            return await self._request_with_retry(
                lambda client: client.get(url, params=params),
                timeout=self.context_timeout,
                edge_id=edge_id,
                error_code="EDGE_CONTEXT_FETCH_FAILED",
                error_label="Edge context endpoint",
            )
        except ValueError as exc:
            # Non-JSON body — surface as ValueError for the caller to map.
            raise exc
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 — final fallback after retries
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_CONTEXT_FETCH_FAILED",
                    "message": f"Failed to request context from edge `{edge_id}`: {exc}",
                },
            ) from exc

    async def _post_json(
        self,
        url: str,
        *,
        json_body: dict[str, Any],
        edge_id: str,
    ) -> Any:
        try:
            return await self._request_with_retry(
                lambda client: client.post(url, json=json_body),
                timeout=self.action_timeout,
                edge_id=edge_id,
                error_code="EDGE_ACTION_FAILED",
                error_label="Edge action endpoint",
            )
        except ValueError as exc:
            raise exc
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 — final fallback after retries
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_ACTION_FAILED",
                    "message": f"Failed to dispatch action to edge `{edge_id}`: {exc}",
                },
            ) from exc

    async def _request_with_retry(
        self,
        send,
        *,
        timeout: float,
        edge_id: str,
        error_code: str,
        error_label: str,
    ) -> Any:
        """Execute an httpx request with transient-error retry + exponential
        backoff. 4xx responses raise immediately (caller mistake); ConnectError
        / ReadTimeout / 5xx / 429 are retried up to `max_retries` times.

        On final failure raises HTTPException(503) with `error_code`. A non-JSON
        2xx body raises ValueError for the caller to map to a per-call error.
        """
        client_kwargs: dict[str, Any] = {"timeout": timeout}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        last_status: int | None = None
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(**client_kwargs) as client:
                    response = await send(client)
            except _RETRYABLE_NETWORK_EXC as exc:
                if attempt >= self.max_retries:
                    raise HTTPException(
                        status_code=503,
                        detail={
                            "error_code": error_code,
                            "message": f"{error_label} unreachable after {attempt + 1} attempts: {exc}",
                        },
                    ) from exc
                await self._backoff(attempt)
                continue
            except httpx.HTTPError as exc:
                # Other transport errors are not retried.
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error_code": error_code,
                        "message": f"Failed to reach edge `{edge_id}`: {exc}",
                    },
                ) from exc

            status = response.status_code
            if _is_retryable_status(status):
                last_status = status
                if attempt >= self.max_retries:
                    raise HTTPException(
                        status_code=503,
                        detail={
                            "error_code": error_code,
                            "message": f"{error_label} returned HTTP {status} after {attempt + 1} attempts.",
                        },
                    )
                await self._backoff(attempt)
                continue
            # Non-retryable: raise on 4xx, otherwise parse the 2xx body.
            response.raise_for_status()
            return response.json()

        # Should be unreachable, but keep a deterministic error if the loop exits.
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": error_code,
                "message": f"{error_label} request exhausted retries (last status {last_status}).",
            },
        )

    async def _backoff(self, attempt: int) -> None:
        if self.backoff_seconds <= 0:
            return
        # Exponential backoff: 0.5s, 1s, 2s, ...
        await asyncio.sleep(self.backoff_seconds * (2 ** attempt))

    def _load_edge_url_map(self, edge_url_map: dict[str, str] | None) -> dict[str, str]:
        raw_map: Any = edge_url_map
        if raw_map is None:
            serialized = os.getenv("EDGE_CONTEXT_URL_MAP", "{}").strip() or "{}"
            try:
                raw_map = json.loads(serialized)
            except json.JSONDecodeError:
                raw_map = {}
        if not isinstance(raw_map, dict):
            return {}

        normalized: dict[str, str] = {}
        for raw_edge_id, raw_base_url in raw_map.items():
            if not isinstance(raw_edge_id, str) or not isinstance(raw_base_url, str):
                continue
            edge_id = raw_edge_id.strip()
            base_url = raw_base_url.strip()
            if not SAFE_EDGE_ID_RE.fullmatch(edge_id):
                continue
            normalized_url = self._normalize_base_url(base_url)
            if normalized_url:
                normalized[edge_id] = normalized_url
        return normalized

    def _validate_edge_id(self, edge_id: str) -> str:
        if not isinstance(edge_id, str):
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_UNSAFE_EDGE_ID",
                    "message": "edge_id must be a string.",
                },
            )
        normalized = edge_id.strip()
        if not SAFE_EDGE_ID_RE.fullmatch(normalized):
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_UNSAFE_EDGE_ID",
                    "message": f"edge_id `{edge_id}` does not match the safe edge identifier policy.",
                },
            )
        return normalized

    def _validate_token(self, value: str, *, field_name: str) -> str:
        if not isinstance(value, str):
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_INVALID_ARGUMENT",
                    "message": f"{field_name} must be a string.",
                },
            )
        normalized = value.strip()
        if not normalized:
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_INVALID_ARGUMENT",
                    "message": f"{field_name} must not be empty.",
                },
            )
        if any(character in normalized for character in ("/", "?", "#", "&")):
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_INVALID_ARGUMENT",
                    "message": f"{field_name} contains unsupported URL characters.",
                },
            )
        return normalized

    def _require_base_url(self, edge_id: str) -> str:
        base_url = self.edge_url_map.get(edge_id)
        if not base_url:
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_UNMAPPED_EDGE",
                    "message": f"edge_id `{edge_id}` is not mapped in EDGE_CONTEXT_URL_MAP.",
                },
            )
        return base_url

    def _normalize_base_url(self, candidate: str) -> str | None:
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"}:
            return None
        if not parsed.netloc:
            return None
        if parsed.username or parsed.password:
            return None
        if parsed.path not in {"", "/"}:
            return None
        if parsed.params or parsed.query or parsed.fragment:
            return None
        return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
