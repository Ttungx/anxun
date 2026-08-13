from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from app.domain.commands import COMMAND_RESOLVE_CASE, DomainCommand
from app.domain.service import DomainCommandService


class _FakeStore:
    def __init__(self, case: dict | None) -> None:
        self.case = case
        self.resolve_calls = 0

    def get_case(self, case_id: str):
        return self.case

    def resolve_case(self, case_id: str, **kwargs):
        self.resolve_calls += 1
        if self.case is not None:
            self.case = {**self.case, **kwargs, "status": kwargs.get("status", "resolved")}
        return self.case

    def insert_domain_audit(self, envelope: dict) -> None:
        return None


class DomainPolicyEnforceTests(unittest.TestCase):
    def test_default_dry_run_still_writes_when_case_already_resolved(self):
        store = _FakeStore(
            {"case_id": "c1", "status": "resolved", "final_label": "Botnet"}
        )
        service = DomainCommandService(store, policy_dry_run=True, policy_enforce=False)
        result = service.execute(
            DomainCommand(
                command_type=COMMAND_RESOLVE_CASE,
                case_id="c1",
                actor="analyst",
                payload={
                    "final_label": "C2",
                    "final_confidence": 0.9,
                    "resolution_reason": "re-open",
                    "evidence_refs": ["e1"],
                },
            )
        )
        self.assertTrue(result.ok)
        self.assertEqual(store.resolve_calls, 1)

    def test_enforce_denies_terminal_case_without_write(self):
        store = _FakeStore(
            {"case_id": "c1", "status": "resolved", "final_label": "Botnet"}
        )
        service = DomainCommandService(store, policy_dry_run=False, policy_enforce=True)
        result = service.execute(
            DomainCommand(
                command_type=COMMAND_RESOLVE_CASE,
                case_id="c1",
                actor="analyst",
                payload={
                    "final_label": "C2",
                    "final_confidence": 0.9,
                    "resolution_reason": "re-open",
                    "evidence_refs": ["e1"],
                },
            )
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "DOMAIN_POLICY_DENIED")
        self.assertEqual(store.resolve_calls, 0)
        self.assertEqual(store.case["status"], "resolved")
        self.assertEqual(store.case["final_label"], "Botnet")

    def test_enforce_allows_open_case_write(self):
        store = _FakeStore({"case_id": "c2", "status": "open"})
        service = DomainCommandService(store, policy_dry_run=False, policy_enforce=True)
        result = service.execute(
            DomainCommand(
                command_type=COMMAND_RESOLVE_CASE,
                case_id="c2",
                actor="analyst",
                payload={
                    "final_label": "C2",
                    "final_confidence": 0.91,
                    "resolution_reason": "confirmed beacon",
                    "evidence_refs": ["e2"],
                },
            )
        )
        self.assertTrue(result.ok)
        self.assertEqual(store.resolve_calls, 1)
        self.assertEqual(store.case["final_label"], "C2")
