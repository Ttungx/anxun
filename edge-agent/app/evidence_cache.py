from __future__ import annotations

import time
from threading import Lock
from typing import Any, Callable


SUPPORTED_LEVELS = (
    "summary_plus",
    "evidence_plus",
    "correlated_flows",
    "raw_window",
)


class EvidenceCache:
    def __init__(
        self,
        default_ttl_seconds: int = 900,
        time_source: Callable[[], float] | None = None,
    ) -> None:
        self.default_ttl_seconds = max(int(default_ttl_seconds), 1)
        self._time_source = time_source or time.time
        self._items: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = Lock()

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def put(
        self,
        *,
        event_id: str,
        evidence_id: str,
        summary: dict[str, Any],
        evidence: dict[str, Any],
        correlated_flows: list[dict[str, Any]],
        raw_window: dict[str, Any] | None,
        ttl_seconds: int | None = None,
    ) -> None:
        ttl = self.default_ttl_seconds if ttl_seconds is None else max(int(ttl_seconds), 1)
        key = (event_id, evidence_id)
        with self._lock:
            self._evict_expired_locked(self._time_source())
            self._items[key] = {
                "expires_at": self._time_source() + ttl,
                "summary": dict(summary),
                "evidence": dict(evidence),
                "correlated_flows": list(correlated_flows),
                "raw_window": dict(raw_window) if isinstance(raw_window, dict) else raw_window,
            }

    def get(self, event_id: str, evidence_id: str, *, level: str) -> dict[str, Any]:
        if level not in SUPPORTED_LEVELS:
            raise ValueError(f"Unsupported level `{level}`.")

        key = (event_id, evidence_id)
        with self._lock:
            item = self._items.get(key)
            if item is None:
                raise KeyError(key)

            if item["expires_at"] <= self._time_source():
                del self._items[key]
                raise KeyError(key)

            payload = {"summary": item["summary"]}
            if level in {"evidence_plus", "correlated_flows", "raw_window"}:
                payload["evidence"] = item["evidence"]
            if level in {"correlated_flows", "raw_window"}:
                payload["correlated_flows"] = item["correlated_flows"]
            if level == "raw_window":
                payload["raw_window"] = item["raw_window"]
            return payload

    def _evict_expired_locked(self, now: float) -> None:
        expired_keys = [key for key, item in self._items.items() if item["expires_at"] <= now]
        for key in expired_keys:
            del self._items[key]
