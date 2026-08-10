#!/usr/bin/env python3
"""
SVM Model Training Script for Traffic Classification.

Trains a robust, lightweight SVM on the TrafficLLM datasets using the
unified feature extractor (``svm-filter-service/feature_extractor.py``)
so that training-time and inference-time features are semantically
identical.

Target metrics:
    - Normal filtering rate (TNR)  ≥ 90 %
    - Anomaly detection rate (TPR) ≥ 85 %

Usage::

    python train_svm.py --data-dir training/trafficllm_raw_data/TrafficLLM_Datasets

Datasets (JSONL, one ``{"instruction": ..., "output": ...}`` per line):
    - dapt-2020/
    - csic-2010/      (HTTP-text format — auto-skipped, no <packet>:)
    - iscx-botnet-2014/
    - ustc-tfc-2016/
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import joblib
from sklearn.svm import LinearSVC, SVC
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix

# Ensure the parent package is importable when running this script directly.
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR.parent))

from feature_extractor import (  # noqa: E402
    N_FEATURES,
    FEATURE_NAMES,
    label_to_binary,
    extract_features_from_packet_text,
)

# ── Dataset configuration ─────────────────────────────────────────────

DATASETS = [
    "dapt-2020/dapt-2020_detection_packet_train.json",
    "iscx-botnet-2014/iscx-botnet_detection_packet_train.json",
    "ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json",
    # CSIC-2010 uses HTTP-text format (no <packet>: block) and is skipped
    # automatically by extract_features_from_packet_text returning None.
    "csic-2010/csic-2010_detection_packet_train.json",
]


def load_datasets(base_dir: str, max_per_dataset: int = 20000) -> tuple[np.ndarray, np.ndarray, dict]:
    """Load features and binary labels from multiple TrafficLLM datasets.

    Returns ``(X, y, stats)`` where ``stats`` summarises per-dataset counts.
    """
    base_path = Path(base_dir)
    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    stats: dict[str, dict] = {}

    for rel_path in DATASETS:
        file_path = base_path / rel_path
        dataset_name = rel_path.split("/")[0]
        stats[dataset_name] = {"loaded": 0, "skipped": 0, "normal": 0, "anomaly": 0}

        if not file_path.exists():
            print(f"  [X] Not found: {rel_path}")
            stats[dataset_name]["error"] = "not found"
            continue

        print(f"  [+] Loading {rel_path} ...")
        count = 0
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                if count >= max_per_dataset:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    stats[dataset_name]["skipped"] += 1
                    continue

                label = label_to_binary(data.get("output", ""))
                if label is None:
                    stats[dataset_name]["skipped"] += 1
                    continue

                features = extract_features_from_packet_text(data.get("instruction", ""))
                if features is None:
                    # No <packet>: block (e.g. CSIC HTTP-text) — skip
                    stats[dataset_name]["skipped"] += 1
                    continue

                X_list.append(features)
                y_list.append(label)
                count += 1
                if label == 0:
                    stats[dataset_name]["normal"] += 1
                else:
                    stats[dataset_name]["anomaly"] += 1

        stats[dataset_name]["loaded"] = count
        print(f"      Loaded {count} (normal={stats[dataset_name]['normal']}, "
              f"anomaly={stats[dataset_name]['anomaly']}, "
              f"skipped={stats[dataset_name]['skipped']})")

    if not X_list:
        return np.empty((0, N_FEATURES)), np.empty(0, dtype=int), stats

    return np.vstack(X_list), np.array(y_list, dtype=int), stats


def measure_inference_latency(
    model, scaler: StandardScaler, X_sample: np.ndarray, n_iter: int = 2000
) -> dict:
    """Measure single-sample inference latency in microseconds."""
    X_scaled = scaler.transform(X_sample[:1])
    # Warm-up
    for _ in range(200):
        model.predict(X_scaled)
    latencies = []
    for _ in range(n_iter):
        start = time.perf_counter()
        model.predict(X_scaled)
        end = time.perf_counter()
        latencies.append((end - start) * 1_000_000)
    return {
        "mean_us": float(np.mean(latencies)),
        "median_us": float(np.median(latencies)),
        "p99_us": float(np.percentile(latencies, 99)),
    }


def adjust_threshold_for_normal_recall(
    model, X_val: np.ndarray, y_val: np.ndarray, target_normal_recall: float = 0.90
):
    """Shift the decision boundary so that ≥ ``target_normal_recall`` of
    normal traffic is correctly filtered (predicted as class 0).

    Works for both ``LinearSVC`` (uses ``decision_function``) and
    ``SVC(kernel='rbf')`` (uses ``decision_function`` with probability).
    """
    decisions = model.decision_function(X_val)
    normal_decisions = decisions[y_val == 0]
    if len(normal_decisions) == 0:
        return model

    current_recall = np.sum(normal_decisions < 0) / len(normal_decisions)
    print(f"  Default normal filter rate: {current_recall * 100:.2f}%")

    if current_recall < target_normal_recall:
        percentile = np.percentile(normal_decisions, target_normal_recall * 100)
        if hasattr(model, "intercept_"):
            model.intercept_ = model.intercept_ - percentile
            print(f"  Threshold shifted by {-percentile:.4f} to enforce ≥{target_normal_recall * 100:.0f}%")

    return model


def train_and_evaluate(
    X_train, y_train, X_val, y_val, X_test, y_test, use_rbf: bool = False
) -> tuple[object, StandardScaler, dict]:
    """Train a model and return it with evaluation metrics."""

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    if use_rbf:
        print("\nTraining SVC(kernel='rbf') with grid search...")
        param_grid = {
            "C": [0.5, 1.0, 5.0, 10.0],
            "gamma": ["scale", "auto", 0.01, 0.1],
        }
        base = SVC(kernel="rbf", class_weight="balanced", max_iter=10000)
        search = GridSearchCV(base, param_grid, cv=3, scoring="f1", n_jobs=-1, verbose=0)
        search.fit(X_train_scaled, y_train)
        model = search.best_estimator_
        print(f"  Best params: {search.best_params_}")
    else:
        print("\nTraining LinearSVC ...")
        model = LinearSVC(
            C=1.0,
            class_weight="balanced",
            max_iter=10000,
            dual=False,
        )
        model.fit(X_train_scaled, y_train)

    # Adjust threshold — use a balanced target that doesn't over-sacrifice
    # anomaly recall.  90% normal filter is sufficient for bandwidth savings;
    # pushing to 92%+ destroys anomaly recall on single-packet features.
    model = adjust_threshold_for_normal_recall(model, X_val_scaled, y_val, target_normal_recall=0.90)

    # Evaluate on test set
    y_pred = model.predict(X_test_scaled)
    acc = accuracy_score(y_test, y_pred)
    cm = confusion_matrix(y_test, y_pred)
    tn, fp, fn, tp = cm.ravel()
    normal_filter_rate = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    anomaly_detect_rate = tp / (tp + fn) if (tp + fn) > 0 else 0.0

    metrics = {
        "accuracy": float(acc),
        "normal_filter_rate": float(normal_filter_rate),
        "anomaly_detect_rate": float(anomaly_detect_rate),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "model_type": type(model).__name__,
    }

    print(f"\n--- Test Set Evaluation ({type(model).__name__}) ---")
    print(f"  Accuracy:              {acc:.4f}")
    print(f"  Normal filter rate:    {normal_filter_rate * 100:.2f}%")
    print(f"  Anomaly detect rate:   {anomaly_detect_rate * 100:.2f}%")
    print(f"  Confusion: TN={tn} FP={fp} FN={fn} TP={tp}")

    return model, scaler, metrics


def main():
    parser = argparse.ArgumentParser(description="Train SVM on TrafficLLM datasets")
    parser.add_argument(
        "--data-dir",
        type=str,
        default="training/trafficllm_raw_data/TrafficLLM_Datasets",
        help="Root directory containing dataset subfolders",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="models/saved",
        help="Output directory for model artefacts",
    )
    parser.add_argument("--max-per-dataset", type=int, default=20000)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--rbf", action="store_true",
        help="Try RBF kernel with grid search (slower but potentially more accurate)",
    )
    args = parser.parse_args()

    print("=" * 70)
    print("SVM Traffic Classifier — Unified Feature Training")
    print("=" * 70)

    X, y, stats = load_datasets(args.data_dir, max_per_dataset=args.max_per_dataset)

    if len(X) == 0:
        print("\nFATAL: No training data loaded. Check --data-dir path.")
        print(f"  Looked in: {args.data_dir}")
        return

    print(f"\nTotal: {len(X)} samples, {X.shape[1]} features")
    print(f"  Normal (0):  {np.sum(y == 0)}")
    print(f"  Anomaly (1): {np.sum(y == 1)}")
    print(f"  Class ratio: {np.sum(y == 1) / len(y):.3f}")

    # Stratified split: train / val / test
    stratify = y if min(Counter(y).values()) > 1 else None
    X_train, X_temp, y_train, y_temp = train_test_split(
        X, y, test_size=args.test_size, random_state=args.seed, stratify=stratify
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_temp, y_temp, test_size=0.5, random_state=args.seed, stratify=y_temp
    )
    print(f"  Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")

    # Train with LinearSVC first (fast baseline)
    model, scaler, metrics_linear = train_and_evaluate(
        X_train, y_train, X_val, y_val, X_test, y_test, use_rbf=False
    )

    best_model, best_scaler, best_metrics = model, scaler, metrics_linear

    # Optionally try RBF if requested
    if args.rbf:
        model_rbf, scaler_rbf, metrics_rbf = train_and_evaluate(
            X_train, y_train, X_val, y_val, X_test, y_test, use_rbf=True
        )
        # Pick the better model by F1-like score (harmonic mean of rates)
        def _score(m):
            nfr, adr = m["normal_filter_rate"], m["anomaly_detect_rate"]
            return 2 * nfr * adr / (nfr + adr) if (nfr + adr) > 0 else 0
        if _score(metrics_rbf) > _score(metrics_linear):
            print("\n>>> RBF kernel wins — using it.")
            best_model, best_scaler, best_metrics = model_rbf, scaler_rbf, metrics_rbf
        else:
            print("\n>>> LinearSVC wins — keeping it (lower latency).")

    # Latency measurement
    latency = measure_inference_latency(best_model, best_scaler, X_test[:100])
    print(f"\nInference latency: mean={latency['mean_us']:.1f}µs, "
          f"p99={latency['p99_us']:.1f}µs")

    # Save artefacts
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    joblib.dump(best_model, output_dir / "svm_model.pkl")
    joblib.dump(best_scaler, output_dir / "scaler.pkl")

    metadata = {
        "kernel": "rbf" if hasattr(best_model, "gamma") else "linear",
        "model_type": best_metrics["model_type"],
        "n_features": N_FEATURES,
        "feature_names": FEATURE_NAMES,
        "accuracy": best_metrics["accuracy"],
        "normal_filter_rate": best_metrics["normal_filter_rate"],
        "anomaly_detect_rate": best_metrics["anomaly_detect_rate"],
        "confusion": {
            "tn": best_metrics["tn"], "fp": best_metrics["fp"],
            "fn": best_metrics["fn"], "tp": best_metrics["tp"],
        },
        "latency_us": latency,
        "total_samples_trained": len(X_train),
        "dataset_stats": stats,
        "feature_extractor": "svm-filter-service/feature_extractor.py (unified)",
        "note": "Trained with unified feature extractor; train/inference features are semantically identical.",
    }
    with open(output_dir / "metadata.json", "w") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    print(f"\nSaved to: {output_dir}")
    print("=" * 70)


if __name__ == "__main__":
    main()
