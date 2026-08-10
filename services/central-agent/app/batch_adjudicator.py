from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from .adjudication_helpers import (
    append_review_timeline,
    build_correction_record,
    build_review_context,
    extract_adjudication,
    runner_recorded_correction,
)
from .case_view import build_case_view_bundle
from .cross_edge_correlator import correlate_cross_edge
from .domain import DomainCommand, DomainCommandService, domain_feature_enabled
from .domain.commands import COMMAND_RESOLVE_CASE


logger = logging.getLogger("central-agent.batch-adjudicator")


class BatchAdjudicator:
    def __init__(
        self,
        *,
        store: Any,
        runner_factory: Callable[[], Any],
        interval_seconds: float = 30.0,
        max_concurrency: int = 4,
        enabled: bool = True,
        adjudication_enabled: bool = True,
        correlation_enabled: bool = True,
        correlation_hours: int = 24,
    ) -> None:
        self._store = store
        self._runner_factory = runner_factory
        self._interval_seconds = interval_seconds
        self._enabled = enabled
        self._adjudication_enabled = adjudication_enabled
        self._correlation_enabled = correlation_enabled
        self._correlation_hours = correlation_hours
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._case_locks: dict[str, asyncio.Lock] = {}
        self._case_locks_guard = asyncio.Lock()
        self._wake_event = asyncio.Event()

    def notify_work(self) -> None:
        self._wake_event.set()

    async def run_forever(self) -> None:
        while True:
            try:
                try:
                    await asyncio.wait_for(self._wake_event.wait(), timeout=self._interval_seconds)
                except TimeoutError:
                    pass
                self._wake_event.clear()
                await self._run_once()
            except Exception:
                logger.exception("batch adjudicator loop failed")

    async def _run_once(self) -> None:
        if not self._enabled:
            return

        if self._correlation_enabled:
            try:
                await asyncio.to_thread(
                    correlate_cross_edge,
                    self._store,
                    hours=self._correlation_hours,
                )
            except Exception:
                logger.exception("batch cross-edge correlation failed")

        if not self._adjudication_enabled:
            return

        cases = await asyncio.to_thread(lambda: self._store.list_cases(50, status="new"))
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

        primary_event_id = case.get("primary_event_id")
        primary_event = next(
            (event for event in events if event.get("event_id") == primary_event_id),
            events[0],
        )
        event_payload = primary_event.get("event", {}) if isinstance(primary_event, dict) else {}
        edge_assessment = event_payload.get("edge_assessment", {}) if isinstance(event_payload, dict) else {}
        edge_label = str(edge_assessment.get("edge_label", "Unknown"))

        # 后台裁决路径同样只消费结构化 CaseViewBundle（spec Task 3：
        # review 路径只消费结构化 case view，不裸传全量 events）。
        bundle = await asyncio.to_thread(
            build_case_view_bundle,
            self._store,
            case_id,
            exclude_event_id=primary_event.get("event_id") if isinstance(primary_event, dict) else None,
        )
        correlation = bundle.correlation_summary
        payload = bundle.to_dict()
        runner = self._runner_factory()
        result = await runner.run("adjudicate", payload, case_id=case_id)
        analysis = extract_adjudication(
            result=result,
            edge_label=edge_label,
            edge_confidence=edge_assessment.get("edge_confidence"),
            correlation=correlation,
        )

        if domain_feature_enabled("COMMAND", "true"):
            service = DomainCommandService(self._store)

            def _resolve_via_domain() -> None:
                service.execute(
                    DomainCommand(
                        command_type=COMMAND_RESOLVE_CASE,
                        case_id=case_id,
                        actor="batch_adjudicator",
                        role="batch",
                        runtime="batch-adjudicator",
                        payload={
                            "final_label": analysis["final_label"],
                            "final_confidence": analysis["confidence"],
                            "resolution_reason": analysis["reason"],
                            "status": "resolved",
                            "evidence_refs": [
                                str(primary_event.get("event_id") or "")
                                if isinstance(primary_event, dict)
                                else ""
                            ],
                        },
                    )
                )

            await asyncio.to_thread(_resolve_via_domain)
        else:
            await asyncio.to_thread(
                self._store.resolve_case,
                case_id,
                final_label=analysis["final_label"],
                final_confidence=analysis["confidence"],
                resolution_reason=analysis["reason"],
            )

        decision = "confirm" if analysis["final_label"] == edge_label else "correct"
        review_context = build_review_context(correlation)
        await asyncio.to_thread(
            append_review_timeline,
            self._store,
            case_id=case_id,
            entry_type="case_reviewed",
            payload={
                "decision": decision,
                "final_label": analysis["final_label"],
                "final_confidence": analysis["confidence"],
                "resolution_reason": analysis["reason"],
                "trigger": "batch_adjudicator",
                **review_context,
            },
            agent_role="review",
        )

        if decision == "correct" and not runner_recorded_correction(analysis):
            await asyncio.to_thread(
                self._store.insert_correction,
                build_correction_record(case, primary_event, analysis),
            )
