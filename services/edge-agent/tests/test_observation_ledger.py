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

from app.observation_ledger import (
    ObservationLedger,
    ObservationSignal,
    provider_failed_signal,
    short_flow_signal,
    subject_from_flow_key,
    svm_signal,
)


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

    def test_record_short_flows_sets_observed_and_conservation(self):
        ledger = ObservationLedger()
        ledger.record(svm_signal(subject="ready", prediction=1, confidence=0.9))
        ledger.record_short_flows([("10.0.0.1", 1, "8.8.8.8", 53, "UDP")], observed=2)
        snapshot = ledger.snapshot()
        self.assertEqual(snapshot["counts"]["short_flow"], 1)
        self.assertEqual(snapshot["observed"], 2)
        self.assertTrue(snapshot["conservation"])
        self.assertFalse(short_flow_signal(subject="x").admission_eligible)

    def test_provider_failed_is_not_admission_eligible(self):
        signal = provider_failed_signal(subject="flow-x", reason="SVM_SERVICE_UNAVAILABLE")
        self.assertEqual(signal.disposition, "provider_failed")
        self.assertFalse(signal.admission_eligible)
        self.assertEqual(subject_from_flow_key(("a", 1, "b", 2, "TCP")), "a:1:b:2:TCP")
