from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from app.main import REVIEW_RUNTIME_NAME
from app.main import _build_correction_record
from app.main import _build_review_context
from app.main import _extract_adjudication
from app.main import _runner_recorded_correction
from app.main import create_logger


logger = create_logger()


class BatchAdjudicator:
    def __init__(
        self,
        *,
        store: Any,
        runner_factory: Callable[[], Any],
        interval_seconds: float = 30.0,
        max_concurrency: int = 4,
        enabled: bool = True,
    ) -> None:
        self._store = store
        self._runner_factory = runner_factory
        self._interval_seconds = interval_seconds
        self._enabled = enabled
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._case_locks: dict[str, asyncio.Lock] = {}
        self._case_locks_guard = asyncio.Lock()

    async def run_forever(self) -> None:
        while True:
            try:
                await self._run_once()
            except Exception:
                logger.exception("batch adjudicator loop failed")
            await asyncio.sleep(self._interval_seconds)

    async def _run_once(self) -> None:
        if not self._enabled:
            return

        cases = await asyncio.to_thread(self._store.list_cases, 50, status="new")
        if not cases:
            return

        tasks = [
            asyncio.create_task(self._adjudicate_case(case["case_id"]))
            for case in cases
            if isinstance(case, dict) and isinstance(case.get("case_id"), str)
        ]
        if not tasks:
            return

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.exception("batch adjudicator case task failed", exc_info=result)

    async def _adjudicate_case(self, case_id: str) -> None:
        lock = await self._get_case_lock(case_id)
        if lock.locked():
            return

        async with lock:
            async with self._semaphore:
                try:
                    await self._adjudicate_case_locked(case_id)
                except Exception:
                    logger.exception("batch adjudicator failed for case %s", case_id)

    async def _get_case_lock(self, case_id: str) -> asyncio.Lock:
        async with self._case_locks_guard:
            lock = self._case_locks.get(case_id)
            if lock is None:
                lock = asyncio.Lock()
                self._case_locks[case_id] = lock
            return lock

    async def _adjudicate_case_locked(self, case_id: str) -> None:
        already_reviewed = await asyncio.to_thread(self._store.has_been_reviewed, case_id)
        if already_reviewed:
            return

        case = await asyncio.to_thread(self._store.get_case, case_id)
        if not case:
            return

        events = await asyncio.to_thread(self._store.list_case_events, case_id)
        if not events:
            return

        correlation = await asyncio.to_thread(self._store.build_correlation_summary, case_id)
        primary_event = events[0]
        event_payload = primary_event.get("event", {})
        edge_assessment = event_payload.get("edge_assessment", {})
        edge_label = str(edge_assessment.get("edge_label", "Unknown"))

        payload = {
            "case": case,
            "events": events,
            "correlation": correlation,
        }
        runner = self._runner_factory()
        result = await runner.run("adjudicate", payload, case_id=case_id)
        analysis = _extract_adjudication(
            result=result,
            edge_label=edge_label,
            edge_confidence=edge_assessment.get("edge_confidence"),
            correlation=correlation,
        )

        await asyncio.to_thread(
            self._store.resolve_case,
            case_id,
            final_label=analysis["final_label"],
            final_confidence=analysis["confidence"],
            resolution_reason=analysis["reason"],
        )

        decision = "confirm" if analysis["final_label"] == edge_label else "correct"
        review_context = _build_review_context(correlation)
        await asyncio.to_thread(
            self._store.append_timeline_entry,
            case_id,
            "case_reviewed",
            {
                "decision": decision,
                "final_label": analysis["final_label"],
                "final_confidence": analysis["confidence"],
                "resolution_reason": analysis["reason"],
                "trigger": "batch_adjudicator",
                **review_context,
            },
            agent_role="review",
            runtime=REVIEW_RUNTIME_NAME,
        )

        if decision == "correct" and not _runner_recorded_correction(analysis):
            await asyncio.to_thread(
                self._store.insert_correction,
                _build_correction_record(case, primary_event, analysis),
            )
