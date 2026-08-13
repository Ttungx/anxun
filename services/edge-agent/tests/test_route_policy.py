from __future__ import annotations

import sys
from pathlib import Path

import unittest

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


from app.route_policy import (
    RoutePolicy,
    RouteDecision,
    default_route_policy,
    policy_hash,
    route,
)


class RoutePolicyTests(unittest.TestCase):
    def test_same_policy_fields_same_hash(self):
        p1 = default_route_policy()
        p2 = RoutePolicy(
            policy_id=p1.policy_id,
            revision=p1.revision,
            max_queue=p1.max_queue,
            promotion_confidence=p1.promotion_confidence,
        )
        self.assertEqual(policy_hash(p1), policy_hash(p2))

    def test_changing_max_queue_changes_hash(self):
        p1 = default_route_policy()
        p2 = RoutePolicy(
            policy_id=p1.policy_id,
            revision=p1.revision,
            max_queue=5,
            promotion_confidence=p1.promotion_confidence,
        )
        self.assertNotEqual(policy_hash(p1), policy_hash(p2))

    def test_default_policy_always_enqueue(self):
        p = default_route_policy()
        decision = route(p, queue_depth=999999)
        self.assertEqual(decision.disposition, "enqueue")
        self.assertEqual(decision.policy_id, "hard-cascade")
        self.assertEqual(decision.revision, 1)

    def test_max_queue_2_queue_depth_2_is_expire(self):
        p = RoutePolicy(policy_id="test", revision=1, max_queue=2)
        decision = route(p, queue_depth=2)
        self.assertEqual(decision.disposition, "expire")
        self.assertEqual(decision.policy_id, "test")
        self.assertEqual(decision.revision, 1)
        self.assertEqual(decision.reason, "queue_depth_exceeded (max_queue=2)")

    def test_expire_decision_includes_policy_id_and_hash(self):
        p = RoutePolicy(policy_id="expire-test", revision=2, max_queue=1)
        decision = route(p, queue_depth=1)
        self.assertEqual(decision.disposition, "expire")
        self.assertEqual(decision.policy_id, "expire-test")
        self.assertEqual(decision.revision, 2)
        self.assertIsInstance(decision.policy_hash, str)
        self.assertTrue(len(decision.policy_hash) > 0)
        self.assertEqual(decision.reason, "queue_depth_exceeded (max_queue=1)")


if __name__ == "__main__":
    unittest.main()
