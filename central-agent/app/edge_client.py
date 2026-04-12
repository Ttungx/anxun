from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import HTTPException


class EdgeClient:
    def __init__(self, timeout_seconds: float | None = None) -> None:
        configured_timeout = timeout_seconds
        if configured_timeout is None:
            configured_timeout = float(os.getenv("EDGE_CLIENT_TIMEOUT_SECONDS", "10"))
        self.timeout_seconds = configured_timeout
        self.context_url_template = (
            os.getenv("EDGE_CONTEXT_URL_TEMPLATE", "http://{edge_id}:8002/api/v1/events/{event_id}/context")
            .strip()
            or "http://{edge_id}:8002/api/v1/events/{event_id}/context"
        )

    async def request_context(
        self,
        *,
        edge_id: str,
        event_id: str,
        evidence_id: str,
        level: str,
    ) -> dict[str, Any]:
        url = self.context_url_template.format(edge_id=edge_id, event_id=event_id)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(
                    url,
                    params={"evidence_id": evidence_id, "level": level},
                )
                response.raise_for_status()
                body = response.json()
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

        if not isinstance(body, dict):
            return {
                "event_id": event_id,
                "evidence_id": evidence_id,
                "level": level,
                "payload": {},
            }
        return body
