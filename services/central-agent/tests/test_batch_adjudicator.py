import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))


class RunnerStub:
    def __init__(
        self,
        result=None,
        *,
        error: Exception | None = None,
        gate: asyncio.Event | None = None,
    ):
        self._result = result
        self._error = error
        self._gate = gate
        self.calls: list[dict] = []

    async def run(self, intent: str, payload: dict, *, case_id: str):
        self.calls.append({"intent": intent, "payload": payload, "case_id": case_id})
        if self._gate is not None:
            await self._gate.wait()
        if self._error is not None:
            raise self._error
        return self._result


class StoreStub:
    def __init__(self):
        self.list_cases_calls: list[tuple[int, str | None]] = []
        self.has_been_reviewed_map: dict[str, bool] = {}
        self.cases: dict[str, dict] = {}
        self.events: dict[str, list[dict]] = {}
        self.correlations: dict[str, dict] = {}
        self.timeline: list[dict] = []
        self.resolutions: list[dict] = []
        self.corrections: list[dict] = []

    def list_cases(self, limit: int = 50, *, status: str | None = None):
        self.list_cases_calls.append((limit, status))
        return list(self.cases.values())[:limit]

    def has_been_reviewed(self, case_id: str) -> bool:
        return self.has_been_reviewed_map.get(case_id, False)

    def get_case(self, case_id: str):
        return self.cases.get(case_id)

    def list_case_events(self, case_id: str):
        return list(self.events.get(case_id, []))

    def list_case_timeline(self, case_id: str, limit: int = 200):
        return []

    def build_correlation_summary(self, case_id: str):
        return self.correlations.get(case_id, {"edge_ids": [], "cross_edge_signal_count": 0})

    def recall_strong_rule_candidates(self, recall_keys, *, exclude_event_id=None, top_k=10):
        return []

    def recall_behavior_candidates(self, behavior_signature, *, exclude_event_id=None, top_k=10):
        return []

    def resolve_case(self, case_id: str, *, final_label, final_confidence, resolution_reason):
        self.resolutions.append(
            {
                "case_id": case_id,
                "final_label": final_label,
                "final_confidence": final_confidence,
                "resolution_reason": resolution_reason,
            }
        )

    def append_timeline_entry(self, case_id: str, entry_type: str, payload: dict, **kwargs):
        self.timeline.append(
            {
                "case_id": case_id,
                "entry_type": entry_type,
                "payload": payload,
                "kwargs": kwargs,
            }
        )

    def insert_correction(self, record: dict):
        self.corrections.append(record)


def build_case(case_id: str, *, status: str = "new") -> dict:
    return {
        "case_id": case_id,
        "primary_event_id": f"event-{case_id}",
        "status": status,
        "edge_ids": ["edge-a"],
    }


def build_event(case_id: str, *, edge_label: str = "Botnet") -> dict:
    event_id = f"event-{case_id}"
    return {
        "case_id": case_id,
        "event_id": event_id,
        "edge_id": "edge-a",
        "flow_id": f"flow-{case_id}",
        "event": {
            "identity": {"flow_id": f"flow-{case_id}"},
            "edge_assessment": {
                "edge_label": edge_label,
                "edge_confidence": 0.88,
            },
            "lightweight_evidence": {"key_tokens": ["dns"]},
        },
    }


def build_result(
    *,
    final_label: str,
    confidence: float,
    reason: str,
    reasoning_trace: list[dict] | None = None,
):
    trace = list(reasoning_trace or [])
    if not trace:
        trace = [
            {
                "step": 1,
                "tool": "resolve_case",
                "arguments": {
                    "case_id": "ignored",
                    "final_label": final_label,
                    "confidence": confidence,
                    "reason": reason,
                },
                "finding": {
                    "case_id": "ignored",
                    "status": "resolved",
                    "final_label": final_label,
                },
            }
        ]
    return SimpleNamespace(
        final_label=final_label,
        confidence=confidence,
        reason=reason,
        reasoning_trace=trace,
        analysis={},
        model="mock-case-model",
        provider_response_id="resp-batch",
    )


class BatchAdjudicatorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.batch_adjudicator import BatchAdjudicator

        self.BatchAdjudicator = BatchAdjudicator

    async def test_disabled_mode_does_nothing(self):
        store = StoreStub()
        adjudicator = self.BatchAdjudicator(
            store=store,
            runner_factory=lambda: RunnerStub(),
            enabled=False,
        )

        await adjudicator._run_once()

        self.assertEqual(store.list_cases_calls, [])

    async def test_run_once_lists_new_cases_with_limit_50(self):
        store = StoreStub()
        adjudicator = self.BatchAdjudicator(
            store=store,
            runner_factory=lambda: RunnerStub(),
        )

        await adjudicator._run_once()

        self.assertEqual(store.list_cases_calls, [(50, "new")])

    async def test_already_reviewed_case_is_skipped(self):
        store = StoreStub()
        store.cases["case-1"] = build_case("case-1")
        store.events["case-1"] = [build_event("case-1")]
        store.has_been_reviewed_map["case-1"] = True
        runner = RunnerStub()
        adjudicator = self.BatchAdjudicator(store=store, runner_factory=lambda: runner)

        await adjudicator._run_once()

        self.assertEqual(runner.calls, [])
        self.assertEqual(store.resolutions, [])
        self.assertEqual(store.timeline, [])

    async def test_single_case_resolves_and_appends_case_reviewed(self):
        store = StoreStub()
        store.cases["case-1"] = build_case("case-1")
        store.events["case-1"] = [build_event("case-1", edge_label="Botnet")]
        store.correlations["case-1"] = {
            "edge_ids": ["edge-a", "edge-b"],
            "cross_edge_signal_count": 2,
            "cross_edge_signals": [
                {
                    "signal_type": "shared_identity",
                    "signal_value": "user_id:alice",
                    "edge_ids": ["edge-a", "edge-b"],
                }
            ],
        }
        runner = RunnerStub(
            build_result(
                final_label="Phishing",
                confidence=0.94,
                reason="matched cross-edge phishing pattern",
            )
        )
        adjudicator = self.BatchAdjudicator(store=store, runner_factory=lambda: runner)

        await adjudicator._run_once()

        self.assertEqual(len(store.resolutions), 1)
        self.assertEqual(store.resolutions[0]["final_label"], "Phishing")
        self.assertEqual(len(store.timeline), 1)
        entry = store.timeline[0]
        self.assertEqual(entry["entry_type"], "case_reviewed")
        self.assertEqual(entry["payload"]["decision"], "correct")
        self.assertEqual(entry["payload"]["final_label"], "Phishing")
        self.assertEqual(entry["payload"]["final_confidence"], 0.94)
        self.assertEqual(entry["payload"]["resolution_reason"], "matched cross-edge phishing pattern")
        self.assertEqual(entry["payload"]["trigger"], "batch_adjudicator")
        self.assertEqual(entry["kwargs"]["agent_role"], "review")
        self.assertEqual(entry["kwargs"]["runtime"], "runner")
        self.assertEqual(len(store.corrections), 1)
        self.assertEqual(store.corrections[0]["central_label"], "Phishing")
        # 后台裁决路径现在消费 CaseViewBundle（spec Task 3）。
        payload = runner.calls[0]["payload"]
        self.assertEqual(payload["bundle_version"], "case-view/v1")
        self.assertEqual(payload["case_header"]["case_id"], "case-1")
        self.assertEqual(payload["case_header"]["primary_event_id"], "event-case-1")
        self.assertEqual(
            payload["current_event"]["edge_assessment"]["edge_label"], "Botnet"
        )
        self.assertEqual(payload["correlation_summary"], store.correlations["case-1"])
        self.assertNotIn("events", payload)
        self.assertNotIn("case", payload)

    async def test_same_case_cannot_be_adjudicated_concurrently_twice(self):
        store = StoreStub()
        store.cases["case-1"] = build_case("case-1")
        store.events["case-1"] = [build_event("case-1")]
        gate = asyncio.Event()
        runner = RunnerStub(
            build_result(final_label="Botnet", confidence=0.88, reason="confirmed"),
            gate=gate,
        )
        adjudicator = self.BatchAdjudicator(store=store, runner_factory=lambda: runner)

        first = asyncio.create_task(adjudicator._adjudicate_case("case-1"))
        await asyncio.sleep(0)
        second = asyncio.create_task(adjudicator._adjudicate_case("case-1"))
        await asyncio.sleep(0)
        gate.set()
        await asyncio.gather(first, second)

        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(len(store.resolutions), 1)

    async def test_runner_error_on_one_case_does_not_stop_other_cases(self):
        store = StoreStub()
        store.cases["case-1"] = build_case("case-1")
        store.cases["case-2"] = build_case("case-2")
        store.events["case-1"] = [build_event("case-1")]
        store.events["case-2"] = [build_event("case-2")]

        runners = {
            "case-1": RunnerStub(error=RuntimeError("runner exploded")),
            "case-2": RunnerStub(
                build_result(final_label="Botnet", confidence=0.92, reason="confirmed")
            ),
        }

        def runner_factory():
            class RoutedRunner:
                async def run(self, intent: str, payload: dict, *, case_id: str):
                    return await runners[case_id].run(intent, payload, case_id=case_id)

            return RoutedRunner()

        adjudicator = self.BatchAdjudicator(store=store, runner_factory=runner_factory)

        await adjudicator._run_once()

        self.assertEqual(len(store.resolutions), 1)
        self.assertEqual(store.resolutions[0]["case_id"], "case-2")
        self.assertEqual(len(store.timeline), 1)
        self.assertEqual(store.timeline[0]["case_id"], "case-2")

    async def test_run_forever_can_be_started_and_cancelled(self):
        store = StoreStub()
        gate = asyncio.Event()
        runner = RunnerStub(
            build_result(final_label="Botnet", confidence=0.92, reason="confirmed"),
            gate=gate,
        )
        adjudicator = self.BatchAdjudicator(
            store=store,
            runner_factory=lambda: runner,
            interval_seconds=0.01,
        )
        task = asyncio.create_task(adjudicator.run_forever())
        await asyncio.sleep(0.02)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task


class MainLifespanTests(unittest.IsolatedAsyncioTestCase):
    async def test_lifespan_starts_and_stops_batch_task(self):
        from app import main as main_module

        original_enabled = main_module.BATCH_ADJUDICATOR_ENABLED
        original_batch_class = main_module.BatchAdjudicator
        original_base_url = main_module.llm_client.base_url
        original_api_key = main_module.llm_client.api_key
        original_startup_event = main_module.startup_event
        try:
            main_module.BATCH_ADJUDICATOR_ENABLED = True
            main_module.llm_client.base_url = "http://llm.example"
            main_module.llm_client.api_key = "test-key"
            main_module.startup_event = AsyncMock()

            created_tasks: list[object] = []

            class FakeTask:
                def __init__(self):
                    self.cancel = MagicMock()
                    self.add_done_callback = MagicMock()

                def __await__(self):
                    async def _done():
                        return None

                    return _done().__await__()

            fake_task = FakeTask()
            created_coroutines: list[object] = []

            class DummyAdjudicator:
                def __init__(self, **kwargs):
                    self.kwargs = kwargs
                    self.started = False
                    created_tasks.append(self)

                async def run_forever(self):
                    self.started = True
                    await asyncio.sleep(0)

            def fake_create_task(coro):
                created_coroutines.append(coro)
                coro.close()
                return fake_task

            with patch.object(main_module, "BatchAdjudicator", DummyAdjudicator), patch.object(
                main_module.asyncio,
                "create_task",
                side_effect=fake_create_task,
            ):
                async with main_module.lifespan(main_module.app):
                    self.assertEqual(len(created_tasks), 1)
                    self.assertTrue(main_module._background_tasks)
                    self.assertEqual(len(created_coroutines), 1)

            fake_task.cancel.assert_called_once()
            fake_task.add_done_callback.assert_called_once()
            main_module.startup_event.assert_awaited_once()
        finally:
            main_module.BATCH_ADJUDICATOR_ENABLED = original_enabled
            main_module.llm_client.base_url = original_base_url
            main_module.llm_client.api_key = original_api_key
            main_module.BatchAdjudicator = original_batch_class
            main_module.startup_event = original_startup_event
