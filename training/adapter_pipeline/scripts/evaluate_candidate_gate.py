from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.evaluation import paired_bootstrap_macro_f1_delta
from training.adapter_pipeline.trainer import sha256_file


THRESHOLD_NAMES = {
    "minimum_macro_f1",
    "minimum_macro_f1_delta_vs_base",
    "minimum_macro_f1_delta_vs_flow_rule",
    "minimum_bootstrap_ci95_lower_vs_flow_rule",
    "minimum_contract_ok_rate",
    "minimum_coverage",
    "maximum_benign_false_positive_rate",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prediction_map(report: dict[str, Any], *, field: str = "predicted") -> dict[str, tuple[str, str]]:
    result: dict[str, tuple[str, str]] = {}
    for item in report.get("predictions", []):
        sample_id = item.get("sample_id")
        if not sample_id:
            raise ValueError("Evaluation prediction is missing sample_id")
        if sample_id in result:
            raise ValueError(f"Duplicate evaluation sample_id: {sample_id}")
        prediction = "__abstain__" if field == "predicted" and item.get("abstain") else str(item[field])
        result[str(sample_id)] = (str(item["gold"]), prediction)
    if not result:
        raise ValueError("Evaluation report contains no predictions")
    return result


def evaluate_gate(
    *,
    config: dict[str, Any],
    base_report: dict[str, Any],
    adapter_report: dict[str, Any],
    baseline_report: dict[str, Any],
) -> dict[str, Any]:
    if config.get("status") != "approved_frozen":
        raise ValueError(f"Candidate gate config is not executable: {config.get('status')}")
    thresholds = config.get("thresholds", {})
    if set(thresholds) != THRESHOLD_NAMES or any(value is None for value in thresholds.values()):
        raise ValueError("Candidate gate thresholds are incomplete")
    task_id = str(config["task_id"])
    if base_report.get("task_id") != task_id or adapter_report.get("task_id") != task_id:
        raise ValueError("Candidate gate task_id differs from model evaluation reports")
    if baseline_report.get("task_id") != task_id:
        raise ValueError("Candidate gate task_id differs from baseline report")

    base = _prediction_map(base_report)
    adapter = _prediction_map(adapter_report)
    flow_rule = _prediction_map(baseline_report, field="flow_rule")
    if set(base) != set(adapter) or set(base) != set(flow_rule):
        raise ValueError("Candidate, base, and flow-rule reports use different sample sets")
    sample_ids = sorted(base)
    expected = [adapter[sample_id][0] for sample_id in sample_ids]
    if any(base[sample_id][0] != expected[index] for index, sample_id in enumerate(sample_ids)):
        raise ValueError("Base and adapter gold labels differ")
    if any(flow_rule[sample_id][0] != expected[index] for index, sample_id in enumerate(sample_ids)):
        raise ValueError("Flow-rule and adapter gold labels differ")
    adapter_predictions = [adapter[sample_id][1] for sample_id in sample_ids]
    base_predictions = [base[sample_id][1] for sample_id in sample_ids]
    rule_predictions = [flow_rule[sample_id][1] for sample_id in sample_ids]
    label_universe = base_report.get("labels") or adapter_report.get("labels")
    if not label_universe:
        raise ValueError("Frozen label universe is missing from model reports")

    bootstrap_vs_rule = paired_bootstrap_macro_f1_delta(
        expected=expected,
        candidate=adapter_predictions,
        baseline=rule_predictions,
        label_universe=label_universe,
        resamples=int(config["bootstrap_resamples"]),
        seed=int(config["seed"]),
    )
    adapter_macro_f1 = float(adapter_report["macro_f1"])
    base_macro_f1 = float(base_report["macro_f1"])
    flow_rule_macro_f1 = float(baseline_report["baselines"]["flow_rule"]["macro_f1"])
    values = {
        "minimum_macro_f1": adapter_macro_f1,
        "minimum_macro_f1_delta_vs_base": adapter_macro_f1 - base_macro_f1,
        "minimum_macro_f1_delta_vs_flow_rule": adapter_macro_f1 - flow_rule_macro_f1,
        "minimum_bootstrap_ci95_lower_vs_flow_rule": bootstrap_vs_rule["ci95_lower"],
        "minimum_contract_ok_rate": float(adapter_report["contract_ok_rate"]),
        "minimum_coverage": float(adapter_report["coverage"]),
        "maximum_benign_false_positive_rate": float(
            adapter_report["benign_false_positive_rate"]
        ),
    }
    checks = {
        name: (
            values[name] <= float(thresholds[name])
            if name.startswith("maximum_")
            else values[name] >= float(thresholds[name])
        )
        for name in sorted(THRESHOLD_NAMES)
    }
    unsupported = sorted(
        name
        for name, evidence in adapter_report.get("evidence_support", {}).items()
        if evidence.get("status") == "unsupported"
    )
    declared_unsupported = sorted(str(name) for name in config.get("unsupported_evidence", []))
    checks["unsupported_evidence_matches"] = unsupported == declared_unsupported
    return {
        "schema_version": "tanwei-candidate-gate-report/v1",
        "status": "passed" if all(checks.values()) else "failed",
        "task_id": task_id,
        "sample_count": len(sample_ids),
        "values": values,
        "thresholds": thresholds,
        "checks": checks,
        "bootstrap_vs_flow_rule": bootstrap_vs_rule,
        "unsupported_evidence": unsupported,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a frozen candidate gate without changing thresholds.")
    parser.add_argument("--gate-config", required=True)
    parser.add_argument("--base-report", required=True)
    parser.add_argument("--adapter-report", required=True)
    parser.add_argument("--baseline-report", required=True)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    paths = {name: Path(value).resolve() for name, value in vars(args).items() if name != "report_file"}
    report = evaluate_gate(
        config=_load(paths["gate_config"]),
        base_report=_load(paths["base_report"]),
        adapter_report=_load(paths["adapter_report"]),
        baseline_report=_load(paths["baseline_report"]),
    )
    report["input_sha256"] = {name: sha256_file(path) for name, path in paths.items()}
    output = Path(args.report_file).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
