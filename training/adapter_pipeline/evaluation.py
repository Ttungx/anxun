from __future__ import annotations


def score_predictions(*, expected: list[str], predicted: list[str], contract_ok: list[bool]) -> dict[str, float]:
    total = len(expected)
    correct = sum(1 for observed, inferred in zip(expected, predicted) if observed == inferred)
    labels = sorted(set(expected) | set(predicted))
    per_label_f1: list[float] = []
    for label in labels:
        tp = sum(1 for observed, inferred in zip(expected, predicted) if observed == label and inferred == label)
        fp = sum(1 for observed, inferred in zip(expected, predicted) if observed != label and inferred == label)
        fn = sum(1 for observed, inferred in zip(expected, predicted) if observed == label and inferred != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label_f1.append(f1)
    return {
        "total": total,
        "accuracy": correct / total if total else 0.0,
        "macro_f1": sum(per_label_f1) / len(per_label_f1) if per_label_f1 else 0.0,
        "contract_ok_rate": sum(1 for ok in contract_ok if ok) / total if total else 0.0,
    }
