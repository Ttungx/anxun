"""SVM filter service client.

Encapsulates the HTTP call to ``svm-filter-service`` with proper error
handling and a module-level connection pool for reuse across a single
pcap's many classification requests.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import HTTPException
from loguru import logger

SVM_SERVICE_URL = os.environ.get("SVM_SERVICE_URL", "http://svm-filter-service:8001")
SVM_TIMEOUT_SECONDS = float(os.environ.get("SVM_TIMEOUT_SECONDS", "5.0"))

# Module-level reusable client (created lazily to respect test isolation).
_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=SVM_TIMEOUT_SECONDS)
    return _client


async def close_client() -> None:
    """Close the shared HTTP client (call on shutdown)."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def classify(features: dict[str, Any]) -> dict[str, Any]:
    """Classify a flow's statistical features via the SVM service.

    Returns the raw JSON response ``{prediction, label, confidence, latency_ms}``.

    Raises :class:`fastapi.HTTPException` (503) on any failure.
    """
    url = f"{SVM_SERVICE_URL}/api/classify"
    try:
        client = _get_client()
        response = await client.post(url, json={"features": features})
        response.raise_for_status()
        return response.json()
    except httpx.TimeoutException:
        logger.error(f"SVM service timeout: {url}")
        raise HTTPException(
            status_code=503,
            detail={"error_code": "SVM_SERVICE_UNAVAILABLE", "message": "SVM service timeout"},
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"SVM service error: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "SVM_SERVICE_UNAVAILABLE",
                "message": f"SVM service returned error: {e.response.status_code}",
            },
        )
    except Exception as e:
        logger.error(f"SVM service call failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={"error_code": "SVM_SERVICE_UNAVAILABLE", "message": str(e)},
        )
