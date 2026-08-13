from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


DISPOSITIONS = frozenset(
    {
        "observed",
        "short_flow",
        "svm_negative",
        "svm_positive",
        "provider_failed",
        "still_open",
    }
)


@dataclass
class ObservationSignal:
    producer: str
    disposition: str
    subject: str
    score_semantics: str
    score_value: float | None = None
    admission_eligible: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "producer": self.producer,
            "disposition": self.disposition,
            "subject": self.subject,
            "score_semantics": self.score_semantics,
            "score_value": self.score_value,
            "admission_eligible": self.admission_eligible,
            "reason": self.reason,
        }


@dataclass
class ObservationLedger:
    signals: list[ObservationSignal] = field(default_factory=list)

    def record(self, signal: ObservationSignal) -> None:
        if signal.disposition not in DISPOSITIONS:
            raise ValueError(f"unknown disposition: {signal.disposition}")
        self.signals.append(signal)

    def counts(self) -> dict[str, int]:
        tallies = {name: 0 for name in DISPOSITIONS}
        for signal in self.signals:
            tallies[signal.disposition] += 1
        return tallies

    def conservation_holds(self, *, observed: int) -> bool:
        tallies = self.counts()
        accounted = (
            tallies["short_flow"]
            + tallies["svm_negative"]
            + tallies["svm_positive"]
            + tallies["provider_failed"]
            + tallies["still_open"]
        )
        return observed == accounted

    def snapshot(self) -> dict[str, Any]:
        tallies = self.counts()
        return {
            "signals": [signal.to_dict() for signal in self.signals],
            "counts": tallies,
        }


def svm_signal(
    *,
    subject: str,
    prediction: int,
    confidence: float | None,
) -> ObservationSignal:
    negative = int(prediction) != 1
    return ObservationSignal(
        producer="svm-filter-service",
        disposition="svm_negative" if negative else "svm_positive",
        subject=subject,
        score_semantics="svm_decision_confidence",
        score_value=confidence,
        admission_eligible=False,
        reason="hard_cascade_filter" if negative else "hard_cascade_promote",
    )
