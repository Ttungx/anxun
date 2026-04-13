from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from fastapi import HTTPException

SAFE_EDGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class EdgeClient:
    def __init__(
        self,
        timeout_seconds: float | None = None,
        edge_url_map: dict[str, str] | None = None,
    ) -> None:
        configured_timeout = timeout_seconds
        if configured_timeout is None:
            configured_timeout = float(os.getenv("EDGE_CLIENT_TIMEOUT_SECONDS", "10"))
        self.timeout_seconds = configured_timeout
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

        body = {
            "action_type": safe_action_type,
            "case_id": safe_case_id,
            "event_id": safe_event_id,
            **(payload or {}),
        }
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
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_CONTEXT_FETCH_FAILED",
                    "message": f"Edge context endpoint returned HTTP {exc.response.status_code}.",
                },
            ) from exc
        except httpx.HTTPError as exc:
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
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(url, json=json_body)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_ACTION_FAILED",
                    "message": f"Edge action endpoint returned HTTP {exc.response.status_code}.",
                },
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EDGE_ACTION_FAILED",
                    "message": f"Failed to dispatch action to edge `{edge_id}`: {exc}",
                },
            ) from exc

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
