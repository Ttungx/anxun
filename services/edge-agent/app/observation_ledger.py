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


def subject_from_flow_key(flow_key: object) -> str:
    if isinstance(flow_key, (tuple, list)):
        return ":".join(str(part) for part in flow_key)
    return str(flow_key)


def short_flow_signal(*, subject: str) -> ObservationSignal:
    return ObservationSignal(
        producer="flow-sketch-store",
        disposition="short_flow",
        subject=subject,
        score_semantics="none",
        admission_eligible=False,
        reason="below_prefilter_packet_floor",
    )


def provider_failed_signal(*, subject: str, reason: str) -> ObservationSignal:
    return ObservationSignal(
        producer="svm-filter-service",
        disposition="provider_failed",
        subject=subject,
        score_semantics="none",
        admission_eligible=False,
        reason=reason,
    )


@dataclass
class ObservationLedger:
    signals: list[ObservationSignal] = field(default_factory=list)
    observed: int = 0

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
        observed = int(self.observed)
        return {
            "counts": tallies,
            "observed": observed,
            "conservation": self.conservation_holds(observed=observed),
        }

    def record_short_flows(self, flow_keys: list[object], *, observed: int) -> None:
        for key in flow_keys:
            self.record(short_flow_signal(subject=subject_from_flow_key(key)))
        self.observed = int(observed)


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
