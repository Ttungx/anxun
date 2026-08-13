from __future__ import annotations

import sys
import unittest
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.observation_ledger import ObservationLedger, ObservationSignal, svm_signal


class ObservationLedgerTests(unittest.TestCase):
    def test_svm_negative_is_not_admission_eligible(self):
        signal = svm_signal(subject="flow-a", prediction=0, confidence=0.12)
        self.assertEqual(signal.disposition, "svm_negative")
        self.assertFalse(signal.admission_eligible)
        self.assertEqual(signal.score_semantics, "svm_decision_confidence")

    def test_conservation_counts_every_disposition(self):
        ledger = ObservationLedger()
        ledger.record(ObservationSignal("sketch", "short_flow", "a", "none", reason="lt3"))
        ledger.record(svm_signal(subject="b", prediction=0, confidence=0.2))
        ledger.record(svm_signal(subject="c", prediction=1, confidence=0.9))
        ledger.record(ObservationSignal("svm", "provider_failed", "d", "none", reason="timeout"))
        self.assertTrue(ledger.conservation_holds(observed=4))
        self.assertEqual(ledger.counts()["svm_negative"], 1)

    def test_unknown_disposition_rejected(self):
        ledger = ObservationLedger()
        with self.assertRaises(ValueError):
            ledger.record(ObservationSignal("x", "silent_drop", "y", "none"))
