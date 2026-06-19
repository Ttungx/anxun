import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
import sys
import importlib

from fastapi import BackgroundTasks, HTTPException

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

with patch("pathlib.Path.mkdir", return_value=None):
    main = importlib.import_module("app.main")

from app.edge_routing import resolve_edge_targets


class EdgeRoutingTests(unittest.TestCase):
    def test_build_edge_url_map_defaults_to_edge1_only(self):
        with patch.object(main, "EDGE_URL_MAP_STR", ""):
            targets = main._build_edge_url_map()

        self.assertEqual(
            targets,
            {
                "edge1": "http://edge-agent:8002",
            },
        )

    def test_resolve_edge_targets_defaults_to_single_selected_edge(self):
        targets = resolve_edge_targets(
            selected_edge_id="edge2",
            broadcast_enabled=False,
            broadcast_edge_ids=[],
            edge_url_map={
                "edge1": "http://edge-agent:8002",
                "edge2": "http://edge-agent-edge2:8002",
            },
        )
        self.assertEqual(targets, [("edge2", "http://edge-agent-edge2:8002")])

    def test_resolve_edge_targets_broadcast_returns_all_listed_edges(self):
        targets = resolve_edge_targets(
            selected_edge_id="edge1",
            broadcast_enabled=True,
            broadcast_edge_ids=["edge1", "edge2", "edge3"],
            edge_url_map={
                "edge1": "http://edge-agent:8002",
                "edge2": "http://edge-agent-edge2:8002",
                "edge3": "http://edge-agent-edge3:8002",
            },
        )
        self.assertEqual(targets, [
            ("edge1", "http://edge-agent:8002"),
            ("edge2", "http://edge-agent-edge2:8002"),
            ("edge3", "http://edge-agent-edge3:8002"),
        ])

    def test_resolve_edge_targets_broadcast_false_ignores_broadcast_list(self):
        targets = resolve_edge_targets(
            selected_edge_id="edge2",
            broadcast_enabled=False,
            broadcast_edge_ids=["edge1", "edge2", "edge3"],
            edge_url_map={
                "edge1": "http://edge-agent:8002",
                "edge2": "http://edge-agent-edge2:8002",
                "edge3": "http://edge-agent-edge3:8002",
            },
        )
        self.assertEqual(targets, [("edge2", "http://edge-agent-edge2:8002")])

    def test_resolve_edge_targets_broadcast_skips_unknown_edges(self):
        targets = resolve_edge_targets(
            selected_edge_id="edge1",
            broadcast_enabled=True,
            broadcast_edge_ids=["edge1", "edge_missing"],
            edge_url_map={
                "edge1": "http://edge-agent:8002",
                "edge2": "http://edge-agent-edge2:8002",
            },
        )
        self.assertEqual(targets, [("edge1", "http://edge-agent:8002")])

    def test_resolve_edge_targets_unknown_selected_edge_raises(self):
        with self.assertRaises(ValueError):
            resolve_edge_targets(
                selected_edge_id="edge_missing",
                broadcast_enabled=False,
                broadcast_edge_ids=[],
                edge_url_map={
                    "edge1": "http://edge-agent:8002",
                },
            )

    def test_resolve_edge_targets_broadcast_with_empty_list_falls_back_to_single(self):
        targets = resolve_edge_targets(
            selected_edge_id="edge1",
            broadcast_enabled=True,
            broadcast_edge_ids=[],
            edge_url_map={
                "edge1": "http://edge-agent:8002",
            },
        )
        self.assertEqual(targets, [("edge1", "http://edge-agent:8002")])


class DemoSamplesApiTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.demo_dir = Path(self.tmpdir.name) / "demo_show"
        self.upload_dir = Path(self.tmpdir.name) / "uploads"
        self.demo_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        main.tasks.clear()

    def tearDown(self):
        self.tmpdir.cleanup()
        main.tasks.clear()

    def test_get_demo_samples_lists_only_supported_files(self):
        async def run_test():
            pcap_file = self.demo_dir / "sample_attack.pcap"
            pcapng_file = self.demo_dir / "normal_traffic.pcapng"
            ignored_file = self.demo_dir / "README.txt"
            pcap_file.write_bytes(b"pcap-one")
            pcapng_file.write_bytes(b"pcap-two")
            ignored_file.write_text("ignore me", encoding="utf-8")

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir):
                payload = await main.get_demo_samples()

            self.assertEqual(len(payload), 2)

            sample_by_filename = {item["filename"]: item for item in payload}
            self.assertEqual(
                set(sample_by_filename.keys()),
                {"sample_attack.pcap", "normal_traffic.pcapng"},
            )
            self.assertEqual(sample_by_filename["sample_attack.pcap"]["id"], "sample_attack.pcap")
            self.assertEqual(
                sample_by_filename["sample_attack.pcap"]["display_name"],
                "Sample Attack",
            )
            self.assertEqual(
                sample_by_filename["sample_attack.pcap"]["size_bytes"],
                len(b"pcap-one"),
            )

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_starts_task_for_existing_sample(self):
        async def run_test():
            sample_file = self.demo_dir / "demo_case.pcap"
            sample_file.write_bytes(b"demo payload")
            fake_called = {"value": False}

            async def fake_process_detection(task_id, file_path, original_size, edge_url):
                fake_called["value"] = True
                self.assertEqual(file_path.name, f"{task_id}_demo_case.pcap")
                self.assertEqual(original_size, len(b"demo payload"))
                self.assertIn(task_id, main.tasks)

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir), patch.object(
                main, "UPLOAD_DIR", self.upload_dir
            ), patch.object(main, "process_detection", fake_process_detection):
                background_tasks = BackgroundTasks()
                payload = await main.detect_demo_sample(
                    main.DemoDetectRequest(sample_id="demo_case.pcap"),
                    background_tasks,
                )

            self.assertEqual(payload.status, "success")
            self.assertTrue(payload.task_id)
            self.assertEqual(payload.message, "Detection task started")
            self.assertIn(payload.task_id, main.tasks)

            task = main.tasks[payload.task_id]
            self.assertEqual(task["status"], "pending")
            self.assertEqual(task["stage"], "pending")
            self.assertEqual(task["filename"], "demo_case.pcap")
            self.assertEqual(task["original_size"], len(b"demo payload"))
            self.assertIsNotNone(task["updated_at"])
            self.assertTrue(task["recoverable"])
            self.assertEqual(len(background_tasks.tasks), 1)
            queued = background_tasks.tasks[0]
            self.assertIs(queued.func, fake_process_detection)
            self.assertEqual(queued.args[0], payload.task_id)
            self.assertEqual(queued.args[1], self.upload_dir / f"{payload.task_id}_demo_case.pcap")
            self.assertEqual(queued.args[2], len(b"demo payload"))
            await queued()
            self.assertTrue(fake_called["value"])

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_broadcast_queues_multi_edge_dispatch(self):
        async def run_test():
            sample_file = self.demo_dir / "demo_case.pcap"
            sample_file.write_bytes(b"demo payload")
            queued_calls = {"value": False}

            async def fake_process_detection_multi_edge(task_id, file_path, original_size, edge_targets):
                queued_calls["value"] = True
                self.assertEqual(file_path.name, f"{task_id}_demo_case.pcap")
                self.assertEqual(original_size, len(b"demo payload"))
                self.assertEqual(
                    edge_targets,
                    [
                        ("edge1", "http://edge-agent:8002"),
                        ("edge2", "http://edge-agent-edge2:8002"),
                        ("edge3", "http://edge-agent-edge3:8002"),
                    ],
                )

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir), patch.object(
                main, "UPLOAD_DIR", self.upload_dir
            ), patch.object(
                main, "process_detection_multi_edge", fake_process_detection_multi_edge
            ), patch.dict(
                main.EDGE_URL_MAP,
                {
                    "edge1": "http://edge-agent:8002",
                    "edge2": "http://edge-agent-edge2:8002",
                    "edge3": "http://edge-agent-edge3:8002",
                },
                clear=True,
            ):
                background_tasks = BackgroundTasks()
                payload = await main.detect_demo_sample(
                    main.DemoDetectRequest(
                        sample_id="demo_case.pcap",
                        edge_id="edge1",
                        broadcast_enabled=True,
                        broadcast_edge_ids=["edge1", "edge2", "edge3"],
                    ),
                    background_tasks,
                )

            self.assertEqual(payload.status, "success")
            self.assertEqual(len(background_tasks.tasks), 1)
            queued = background_tasks.tasks[0]
            self.assertIs(queued.func, fake_process_detection_multi_edge)
            self.assertEqual(queued.args[0], payload.task_id)
            self.assertEqual(queued.args[2], len(b"demo payload"))
            await queued()
            self.assertTrue(queued_calls["value"])
            self.assertEqual(main.tasks[payload.task_id]["target_edge_ids"], ["edge1", "edge2", "edge3"])

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_uses_runtime_edge_map_for_discovered_selected_edge(self):
        async def run_test():
            sample_file = self.demo_dir / "demo_case.pcap"
            sample_file.write_bytes(b"demo payload")
            queued_calls = {"value": False}

            async def fake_process_detection(task_id, file_path, original_size, edge_url):
                queued_calls["value"] = True
                self.assertEqual(edge_url, "http://edge-agent-edge2:8002")

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir), patch.object(
                main, "UPLOAD_DIR", self.upload_dir
            ), patch.object(main, "process_detection", fake_process_detection), patch.object(
                main,
                "resolve_runtime_edge_url_map",
                AsyncMock(
                    return_value={
                        "edge1": "http://edge-agent:8002",
                        "edge2": "http://edge-agent-edge2:8002",
                    }
                ),
            ), patch.dict(
                main.EDGE_URL_MAP,
                {
                    "edge1": "http://edge-agent:8002",
                },
                clear=True,
            ):
                background_tasks = BackgroundTasks()
                payload = await main.detect_demo_sample(
                    main.DemoDetectRequest(sample_id="demo_case.pcap", edge_id="edge2"),
                    background_tasks,
                )

            self.assertEqual(payload.status, "success")
            queued = background_tasks.tasks[0]
            self.assertIs(queued.func, fake_process_detection)
            await queued()
            self.assertTrue(queued_calls["value"])

        import asyncio

        asyncio.run(run_test())

    def test_detect_demo_rejects_missing_sample(self):
        async def run_test():
            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir):
                with self.assertRaises(HTTPException) as exc:
                    await main.detect_demo_sample(
                        main.DemoDetectRequest(sample_id="not_found.pcap"),
                        BackgroundTasks(),
                    )
            self.assertEqual(exc.exception.status_code, 404)

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_continues_polling_after_soft_limit_and_completes(self):
        async def run_test():
            task_id = "task-stalled"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            async def fake_sleep(*args, **kwargs):
                return None

            running = FakeResponse(
                {
                    "status": "active",
                    "stage": "deep_analysis",
                    "progress": 68,
                    "overall_progress": 68,
                    "stage_progress": 42,
                    "stage_counters": {"completed": 21, "total": 50, "queued": 29},
                    "message": "deep analysis running",
                    "last_progress_at": "2026-04-20T14:20:00Z",
                }
            )
            completed = FakeResponse(
                {
                    "status": "completed",
                    "stage": "completed",
                    "progress": 100,
                    "overall_progress": 100,
                    "stage_progress": 100,
                    "stage_counters": {"completed": 50, "total": 50, "queued": 0, "inflight": 0},
                    "message": "检测完成",
                    "last_progress_at": "2026-04-20T14:21:00Z",
                }
            )
            final_result = FakeResponse(
                {
                    "meta": {"task_id": task_id},
                    "statistics": {},
                    "threats": [{"id": "threat-001"}],
                    "metrics": {},
                }
            )

            with patch.object(
                main,
                "EDGE_AGENT_POLL_SOFT_LIMIT",
                2,
                create=True,
            ), patch.object(
                main.httpx,
                "post",
                return_value=FakeResponse({"task_id": "agent-stalled"}),
            ), patch.object(
                main.httpx,
                "get",
                side_effect=[running, running, running, completed, final_result],
            ), patch.object(
                main.asyncio,
                "sleep",
                new=fake_sleep,
            ), patch.object(
                main.aiofiles,
                "open",
                return_value=FakeAioFile(),
            ):
                await main.process_detection(
                    task_id,
                    file_path,
                    len(b"payload"),
                    "http://edge-agent:8002",
                )

            self.assertEqual(main.tasks[task_id]["status"], "completed")
            self.assertEqual(main.tasks[task_id]["stage"], "completed")
            self.assertEqual(main.tasks[task_id]["progress"], 100)
            self.assertEqual(main.tasks[task_id]["stage_progress"], 100)
            self.assertEqual(main.tasks[task_id]["message"], "检测完成")
            self.assertEqual(main.tasks[task_id]["result"]["threats"][0]["id"], "threat-001")

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_passthroughs_real_edge_progress(self):
        async def run_test():
            task_id = "task-progress"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            async def fake_sleep(*args, **kwargs):
                return None

            with patch.object(
                main.httpx,
                "post",
                return_value=FakeResponse({"task_id": "agent-progress"}),
            ), patch.object(
                main.httpx,
                "get",
                side_effect=[
                    FakeResponse(
                        {
                            "status": "completed",
                            "stage": "archive_report",
                            "progress": 31,
                            "overall_progress": 31,
                            "stage_progress": 12,
                            "stage_counters": {"processed": 120, "total": 950},
                            "message": "prefiltering",
                            "last_progress_at": "2026-04-20T14:21:00Z",
                        }
                    ),
                    FakeResponse(
                        {
                            "meta": {"task_id": task_id},
                            "statistics": {},
                            "threats": [],
                            "metrics": {},
                        }
                    ),
                ],
            ), patch.object(
                main.asyncio,
                "sleep",
                new=fake_sleep,
            ), patch.object(
                main.aiofiles,
                "open",
                return_value=FakeAioFile(),
            ):
                result = await main._process_single_edge_detection(
                    task_id,
                    b"payload",
                    "demo_case.pcap",
                    "edge1",
                    "http://edge-agent:8002",
                    len(b"payload"),
                )

            self.assertEqual(result["status"], "completed")
            self.assertEqual(main.tasks[task_id]["progress"], 31)
            self.assertEqual(main.tasks[task_id]["stage_progress"], 12)
            self.assertEqual(main.tasks[task_id]["stage_counters"]["processed"], 120)

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_rejects_unsupported_extension(self):
        async def run_test():
            bad_file = self.demo_dir / "bad.txt"
            bad_file.write_text("not pcap", encoding="utf-8")

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir):
                with self.assertRaises(HTTPException) as exc:
                    await main.detect_demo_sample(
                        main.DemoDetectRequest(sample_id="bad.txt"),
                        BackgroundTasks(),
                    )
            self.assertEqual(exc.exception.status_code, 400)

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_rejects_unavailable_selected_edge(self):
        async def run_test():
            sample_file = self.demo_dir / "demo_case.pcap"
            sample_file.write_bytes(b"demo payload")
            background_tasks = BackgroundTasks()

            with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir), patch.object(
                main, "UPLOAD_DIR", self.upload_dir
            ), patch.dict(
                main.EDGE_URL_MAP,
                {
                    "edge1": "http://edge-agent:8002",
                },
                clear=True,
            ):
                with self.assertRaises(HTTPException) as exc:
                    await main.detect_demo_sample(
                        main.DemoDetectRequest(sample_id="demo_case.pcap", edge_id="edge3"),
                        background_tasks,
                    )

            self.assertEqual(exc.exception.status_code, 400)
            self.assertIn("edge3", exc.exception.detail)
            self.assertEqual(background_tasks.tasks, [])
            self.assertEqual(main.tasks, {})

        import asyncio
        asyncio.run(run_test())

    def test_detect_demo_rejects_path_traversal_sample_id(self):
        async def run_test():
            for invalid_sample_id in ("../sample.pcap", "/tmp/sample.pcap"):
                with patch.object(main, "DEMO_SAMPLES_DIR", self.demo_dir):
                    with self.assertRaises(HTTPException) as exc:
                        await main.detect_demo_sample(
                            main.DemoDetectRequest(sample_id=invalid_sample_id),
                            BackgroundTasks(),
                        )
                self.assertEqual(exc.exception.status_code, 400)

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_marks_status_completed(self):
        async def run_test():
            task_id = "task-completed"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            async def fake_sleep(*args, **kwargs):
                return None

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-1"})), patch.object(
                main.httpx,
                "get",
                side_effect=[
                    FakeResponse({"stage": "completed"}),
                    FakeResponse({"meta": {"task_id": task_id}}),
                ],
            ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
                main.aiofiles, "open", return_value=FakeAioFile()
            ):
                await main.process_detection(task_id, file_path, len(b"payload"), "http://edge-agent:8002")

            self.assertEqual(main.tasks[task_id]["status"], "completed")

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_marks_status_failed(self):
        async def run_test():
            task_id = "task-failed"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            async def fake_sleep(*args, **kwargs):
                return None

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-2"})), patch.object(
                main.httpx,
                "get",
                return_value=FakeResponse({"stage": "failed", "error": "boom"}),
            ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
                main.aiofiles, "open", return_value=FakeAioFile()
            ):
                await main.process_detection(task_id, file_path, len(b"payload"), "http://edge-agent:8002")

            self.assertEqual(main.tasks[task_id]["status"], "failed")
            self.assertEqual(main.tasks[task_id]["stage"], "failed")

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_marks_status_failed_on_poll_timeout(self):
        async def run_test():
            task_id = "task-timeout"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            async def fake_sleep(*args, **kwargs):
                return None

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-timeout"})), patch.object(
                main.httpx,
                "get",
                return_value=FakeResponse({"stage": "llm_inference", "progress": 75, "message": "still running"}),
            ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
                main.aiofiles, "open", return_value=FakeAioFile()
            ):
                await main.process_detection(task_id, file_path, len(b"payload"), "http://edge-agent:8002")

            self.assertEqual(main.tasks[task_id]["status"], "failed")
            self.assertEqual(main.tasks[task_id]["stage"], "failed")
            self.assertIn("timeout", main.tasks[task_id]["error"].lower())
            self.assertIn("超时", main.tasks[task_id]["message"])

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_allows_long_running_edge_agent_before_timeout(self):
        async def run_test():
            task_id = "task-long-running"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            async def fake_sleep(*args, **kwargs):
                return None

            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            running_responses = [
                FakeResponse({"stage": "llm_inference", "progress": 75, "message": "still running"})
                for _ in range(200)
            ]

            with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-slow"})), patch.object(
                main.httpx,
                "get",
                side_effect=running_responses
                + [
                    FakeResponse({"stage": "completed"}),
                    FakeResponse({"meta": {"task_id": task_id}}),
                ],
            ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
                main.aiofiles, "open", return_value=FakeAioFile()
            ):
                await main.process_detection(task_id, file_path, len(b"payload"), "http://edge-agent:8002")

            self.assertEqual(main.tasks[task_id]["status"], "completed")

        import asyncio
        asyncio.run(run_test())

    def test_process_detection_multi_edge_dispatches_all_targets(self):
        async def run_test():
            task_id = "task-broadcast"
            file_path = self.upload_dir / "demo_case.pcap"
            file_path.write_bytes(b"payload")
            main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))
            main.tasks[task_id]["edge_id"] = "edge1"
            main.tasks[task_id]["target_edge_ids"] = ["edge1", "edge2", "edge3"]
            dispatched = []

            async def fake_process_single_edge(
                task_id_arg, file_content, file_name, edge_id, edge_url, original_size
            ):
                dispatched.append((edge_id, edge_url, file_name, file_content))
                self.assertEqual(original_size, len(b"payload"))
                return {
                    "edge_id": edge_id,
                    "edge_url": edge_url,
                    "status": "completed",
                    "result": {
                        "meta": {"task_id": f"{task_id_arg}-{edge_id}"},
                        "statistics": {"anomaly_flows_detected": 1},
                        "threats": [],
                        "incidents": [],
                        "metrics": {},
                    },
                }

            class FakeAioFile:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def read(self):
                    return b"payload"

            with patch.object(main, "_process_single_edge_detection", fake_process_single_edge), patch.object(
                main.aiofiles, "open", return_value=FakeAioFile()
            ):
                await main.process_detection_multi_edge(
                    task_id,
                    file_path,
                    len(b"payload"),
                    [
                        ("edge1", "http://edge-agent:8002"),
                        ("edge2", "http://edge-agent-edge2:8002"),
                        ("edge3", "http://edge-agent-edge3:8002"),
                    ],
                )

            self.assertEqual(
                [edge_id for edge_id, *_ in dispatched],
                ["edge1", "edge2", "edge3"],
            )
            self.assertEqual(main.tasks[task_id]["status"], "completed")
            self.assertIn("edge_results", main.tasks[task_id])
            self.assertEqual(
                sorted(main.tasks[task_id]["edge_results"].keys()),
                ["edge1", "edge2", "edge3"],
            )
            self.assertEqual(main.tasks[task_id]["result"]["meta"]["task_id"], f"{task_id}-edge1")

        import asyncio
        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()
