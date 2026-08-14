from __future__ import annotations

from collections.abc import Iterable, Sequence
import random
from typing import Any


def _validate_lengths(**series: Sequence[object]) -> None:
    lengths = {name: len(values) for name, values in series.items()}
    if len(set(lengths.values())) > 1:
        raise ValueError(f"Evaluation series lengths differ: {lengths}")


def select_stratified_rows(
    rows: Sequence[dict[str, Any]],
    *,
    max_rows: int,
    label_order: Sequence[str],
) -> list[dict[str, Any]]:
    """Select a deterministic label round-robin subset for bounded evaluation."""
    if max_rows < 0 or max_rows >= len(rows):
        return list(rows)
    if max_rows == 0:
        return []
    buckets: dict[str, list[dict[str, Any]]] = {str(label): [] for label in label_order}
    for row in rows:
        label = str(row.get("source_label") or row.get("target", {}).get("raw_label", ""))
        buckets.setdefault(label, []).append(row)
    selected: list[dict[str, Any]] = []
    depth = 0
    while len(selected) < max_rows:
        added = False
        for label in label_order:
            bucket = buckets.get(str(label), [])
            if depth < len(bucket):
                selected.append(bucket[depth])
                added = True
                if len(selected) == max_rows:
                    break
        if not added:
            break
        depth += 1
    return selected


def _label_metrics(
    *,
    expected: Sequence[str],
    predicted: Sequence[str],
    labels: Sequence[str],
) -> tuple[dict[str, dict[str, float | int]], float]:
    metrics: dict[str, dict[str, float | int]] = {}
    f1_values: list[float] = []
    for label in labels:
        tp = sum(1 for observed, inferred in zip(expected, predicted) if observed == label and inferred == label)
        fp = sum(1 for observed, inferred in zip(expected, predicted) if observed != label and inferred == label)
        fn = sum(1 for observed, inferred in zip(expected, predicted) if observed == label and inferred != label)
        support = sum(1 for observed in expected if observed == label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        metrics[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
            "predicted": tp + fp,
        }
        f1_values.append(f1)
    macro_f1 = sum(f1_values) / len(f1_values) if f1_values else 0.0
    return metrics, macro_f1


def score_predictions(
    *,
    expected: list[str],
    predicted: list[str],
    contract_ok: list[bool],
    abstained: list[bool] | None = None,
    label_universe: Iterable[str] | None = None,
    benign_labels: Iterable[str] = (),
) -> dict[str, Any]:
    abstained = abstained if abstained is not None else [False] * len(expected)
    _validate_lengths(
        expected=expected,
        predicted=predicted,
        contract_ok=contract_ok,
        abstained=abstained,
    )
    total = len(expected)
    effective_predicted = [
        "__abstain__" if did_abstain else inferred
        for inferred, did_abstain in zip(predicted, abstained)
    ]
    correct = sum(
        1
        for observed, inferred in zip(expected, effective_predicted)
        if observed == inferred
    )
    labels = sorted(set(label_universe or ()) or set(expected))
    per_label, macro_f1 = _label_metrics(
        expected=expected,
        predicted=effective_predicted,
        labels=labels,
    )
    confusion_labels = sorted(set(labels) | set(effective_predicted))
    confusion_matrix = {
        observed: {
            inferred: sum(
                1
                for gold, prediction in zip(expected, effective_predicted)
                if gold == observed and prediction == inferred
            )
            for inferred in confusion_labels
        }
        for observed in labels
    }
    covered = sum(1 for did_abstain in abstained if not did_abstain)
    covered_correct = sum(
        1
        for observed, inferred, did_abstain in zip(expected, predicted, abstained)
        if not did_abstain and observed == inferred
    )
    selective_accuracy = covered_correct / covered if covered else 0.0
    benign = frozenset(str(label) for label in benign_labels)
    benign_support = sum(1 for observed in expected if observed in benign)
    benign_false_positives = sum(
        1
        for observed, inferred, did_abstain in zip(expected, predicted, abstained)
        if observed in benign and not did_abstain and inferred not in benign
    )
    return {
        "total": total,
        "accuracy": correct / total if total else 0.0,
        "macro_f1": macro_f1,
        "contract_ok_rate": sum(1 for ok in contract_ok if ok) / total if total else 0.0,
        "coverage": covered / total if total else 0.0,
        "selective_accuracy": selective_accuracy,
        "selective_risk": 1.0 - selective_accuracy if covered else 0.0,
        "abstain_count": total - covered,
        "abstain_rate": (total - covered) / total if total else 0.0,
        "benign_support": benign_support,
        "benign_false_positives": benign_false_positives,
        "benign_false_positive_rate": (
            benign_false_positives / benign_support if benign_support else 0.0
        ),
        "labels": labels,
        "per_label": per_label,
        "confusion_matrix": confusion_matrix,
    }


def paired_bootstrap_macro_f1_delta(
    *,
    expected: list[str],
    candidate: list[str],
    baseline: list[str],
    label_universe: Iterable[str],
    resamples: int = 2000,
    seed: int = 42,
) -> dict[str, float | int]:
    _validate_lengths(expected=expected, candidate=candidate, baseline=baseline)
    if not expected:
        raise ValueError("Paired bootstrap requires at least one evaluation row")
    if resamples < 100:
        raise ValueError("Paired bootstrap requires at least 100 resamples")
    labels = sorted(set(label_universe))
    if not labels:
        raise ValueError("Paired bootstrap requires a frozen label universe")

    def macro_f1(gold: Sequence[str], inferred: Sequence[str]) -> float:
        return _label_metrics(expected=gold, predicted=inferred, labels=labels)[1]

    observed_delta = macro_f1(expected, candidate) - macro_f1(expected, baseline)
    rng = random.Random(seed)
    deltas: list[float] = []
    for _ in range(resamples):
        indices = [rng.randrange(len(expected)) for _ in expected]
        sampled_expected = [expected[index] for index in indices]
        sampled_candidate = [candidate[index] for index in indices]
        sampled_baseline = [baseline[index] for index in indices]
        deltas.append(
            macro_f1(sampled_expected, sampled_candidate)
            - macro_f1(sampled_expected, sampled_baseline)
        )
    deltas.sort()
    lower_index = max(0, int(resamples * 0.025) - 1)
    upper_index = min(resamples - 1, int(resamples * 0.975))
    return {
        "observed_delta": observed_delta,
        "ci95_lower": deltas[lower_index],
        "ci95_upper": deltas[upper_index],
        "resamples": resamples,
        "seed": seed,
    }
