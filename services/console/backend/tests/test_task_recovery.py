import sys
import importlib
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

with patch("pathlib.Path.mkdir", return_value=None):
    main = importlib.import_module("app.main")


class TaskRecoveryApiTests(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        main.tasks.clear()

    async def test_get_active_tasks_returns_recoverable_tasks_sorted_by_updated_at(self):
        main.tasks.clear()
        main.tasks["task-old"] = {
            "task_id": "task-old",
            "status": "active",
            "stage": "flow_sketch",
            "progress": 18,
            "overall_progress": 18,
            "stage_progress": 44,
            "stage_counters": {"packets_ingested": 640},
            "filename": "older.pcap",
            "last_progress_at": "2026-04-20T10:00:00Z",
            "updated_at": "2026-04-20T10:00:01Z",
            "recoverable": True,
        }
        main.tasks["task-new"] = {
            "task_id": "task-new",
            "status": "stalled",
            "stage": "deep_analysis",
            "progress": 72,
            "overall_progress": 72,
            "stage_progress": 36,
            "stage_counters": {"queued": 12, "inflight": 2, "completed": 18},
            "filename": "newer.pcap",
            "last_progress_at": "2026-04-20T10:10:00Z",
            "updated_at": "2026-04-20T10:10:05Z",
            "recoverable": True,
        }
        main.tasks["task-complete"] = {
            "task_id": "task-complete",
            "status": "completed",
            "stage": "completed",
            "progress": 100,
            "filename": "done.pcap",
            "updated_at": "2026-04-20T09:59:00Z",
            "recoverable": False,
        }

        payload = await main.get_active_tasks()

        self.assertEqual([item["task_id"] for item in payload], ["task-new", "task-old"])
        self.assertEqual(payload[0]["status"], "stalled")
        self.assertTrue(payload[0]["recoverable"])
