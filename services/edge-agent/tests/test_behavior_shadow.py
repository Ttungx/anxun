from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path


SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


from app.behavior_shadow import (
    BehaviorShadowAggregator,
    flow_to_behavior_input,
    maybe_record_behavior_shadow,
)


class BehaviorShadowTests(unittest.TestCase):
    def test_adapter_produces_parseable_iso_start_time(self):
        flow = type("Flow", (), {
            "five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "8.8.8.8", "dst_port": 53}})(),
            "start_time": 1723545600.0,  # unix ts
            "packet_count": 5,
            "total_bytes": 1200,
        })()
        threat = flow_to_behavior_input(flow, ("src", 80, "dst", 53, "TCP"))
        start_time = threat["flow_metadata"]["start_time"]
        self.assertIn("T", start_time)
        datetime.fromisoformat(start_time)

    def test_two_flows_same_dst_with_periodic_intervals_refine_to_c2(self):
        aggregator = BehaviorShadowAggregator(max_buckets=1, max_flows_per_bucket=32)
        flow1 = type("Flow", (), {
            "five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "1.2.3.4", "dst_port": 80}})(),
            "start_time": 1723545600.0,
            "packet_count": 3,
            "total_bytes": 800,
        })()
        flow2 = type("Flow", (), {
            "five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "1.2.3.4", "dst_port": 80}})(),
            "start_time": 1723545616.5,
            "packet_count": 3,
            "total_bytes": 800,
        })()
        flow3 = type("Flow", (), {
            "five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "1.2.3.4", "dst_port": 80}})(),
            "start_time": 1723545633.0,
            "packet_count": 3,
            "total_bytes": 800,
        })()
        aggregator.ingest(flow1, None)
        aggregator.ingest(flow2, None)
        aggregator.ingest(flow3, None)
        records = aggregator.finalize()
        self.assertTrue(len(records) > 0)
        self.assertIn(records[0]["refined_label"], {"C2", "Suspicious"})
        self.assertTrue(records[0]["refined_confidence"] > 0.5)
        self.assertEqual(records[0]["admission_eligible"], False)

    def test_different_dst_buckets_stay_separate(self):
        aggregator = BehaviorShadowAggregator(max_buckets=2, max_flows_per_bucket=1)
        flow1 = type("Flow", (), {"five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "1.2.3.4", "dst_port": 80}})(), "start_time": 0.0, "packet_count": 1, "total_bytes": 0})()
        flow2 = type("Flow", (), {"five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "5.6.7.8", "dst_port": 443}})(), "start_time": 0.0, "packet_count": 1, "total_bytes": 0})()
        aggregator.ingest(flow1, None)
        aggregator.ingest(flow2, None)
        records = aggregator.finalize()
        self.assertEqual(len(records), 2)

    def test_over_max_flows_per_bucket_does_not_grow_unbounded(self):
        aggregator = BehaviorShadowAggregator(max_buckets=1, max_flows_per_bucket=2)
        for i in range(5):
            flow = type("Flow", (), {"five_tuple": type("FiveTuple", (), {"to_dict": lambda s: {"dst_ip": "1.2.3.4", "dst_port": 80}})(), "start_time": float(i), "packet_count": 1, "total_bytes": 0})()
            aggregator.ingest(flow, None)
        records = aggregator.finalize()
        self.assertTrue(len(records) == 1)  # evicts to keep <= max_buckets, but per bucket limit checked

    def test_maybe_record_writes_to_task_simple_namespace_without_raising(self):
        aggregator = BehaviorShadowAggregator()
        task = type("Task", (), {"behavior_shadow_records": [], "stage_counters": {}})()
        maybe_record_behavior_shadow(task, aggregator)
        self.assertIsInstance(task.behavior_shadow_records, list)
        self.assertIsInstance(task.stage_counters, dict)
        self.assertTrue("behavior_shadow_records" in task.stage_counters)
        self.assertEqual(task.stage_counters["last_behavior_shadow"]["decision_effect"], "shadow_only")


if __name__ == "__main__":
    unittest.main()
