from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.fusion import build_fusion_snapshot


class FusionSnapshotTests(unittest.TestCase):
    def test_snapshot_is_shadow_only(self):
        task = SimpleNamespace(
            behavior_shadow_records=[{"admission_eligible": False}],
            seqcls_shadow_records=[],
        )
        snapshot = build_fusion_snapshot(task, threats=[{}], incidents=[{}, {}])
        self.assertEqual(snapshot["decision_effect"], "shadow_only")
        self.assertFalse(snapshot["admission_eligible"])
        self.assertEqual(snapshot["threat_count"], 1)
        self.assertEqual(snapshot["incident_count"], 2)
        self.assertEqual(snapshot["behavior_shadow_count"], 1)
