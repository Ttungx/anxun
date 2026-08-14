from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def build_run_receipt(run_root: Path, *, require_resume: bool) -> dict[str, Any]:
    preflight = _load(run_root / "preflight.json")
    base_evaluation = _load(run_root / "base_evaluation.json")
    run_report = _load(run_root / "run" / "run_report.json")
    evaluation = _load(run_root / "evaluation.json")
    adapter_validation = _load(run_root / "adapter_validation.json")

    checks = {
        "profile_hash_matches": preflight["profile_sha256"] == run_report["profile_sha256"],
        "training_source_identity_matches": (
            preflight["training_source_identity_sha256"]
            == run_report["training_source_identity_sha256"]
        ),
        "dataset_hash_matches": (
            preflight["dataset_manifest_sha256"] == run_report["dataset_manifest_sha256"]
        ),
        "model_config_hash_matches": (
            preflight["model_config_sha256"]
            == run_report["base_config_sha256"]
            == base_evaluation["model_config_sha256"]
            == evaluation["model_config_sha256"]
            == adapter_validation["model_config_sha256"]
        ),
        "planned_steps_completed": (
            run_report["global_step"] == run_report["planned_total_steps"]
        ),
        "adapter_logits_finite": adapter_validation.get("logits_finite") is True,
        "evaluation_row_count_matches": base_evaluation["total"] == evaluation["total"],
        "adapter_hash_recorded": bool(adapter_validation.get("adapter_weights_sha256")),
    }
    resumed_from_global_step = run_report.get("resumed_from_global_step")
    if require_resume:
        checks["resume_recorded"] = (
            bool(run_report.get("resume_from_checkpoint"))
            and isinstance(resumed_from_global_step, int)
            and 0 < resumed_from_global_step < run_report["global_step"]
        )
    failed = sorted(name for name, passed in checks.items() if not passed)
    if failed:
        raise RuntimeError(f"Training run receipt checks failed: {failed}")

    return {
        "schema_version": "tanwei-training-run-receipt/v1",
        "status": "passed",
        "profile": run_report["profile"],
        "profile_sha256": run_report["profile_sha256"],
        "training_source_identity_sha256": run_report["training_source_identity_sha256"],
        "dataset_manifest_sha256": run_report["dataset_manifest_sha256"],
        "base_identity_sha256": preflight["base_identity_sha256"],
        "adapter_weights_sha256": adapter_validation["adapter_weights_sha256"],
        "global_step": run_report["global_step"],
        "resumed_from_global_step": resumed_from_global_step,
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a complete bounded training run receipt.")
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--report-file")
    parser.add_argument("--require-resume", action="store_true")
    args = parser.parse_args()

    run_root = Path(args.run_root).resolve()
    receipt = build_run_receipt(run_root, require_resume=args.require_resume)
    report_path = Path(args.report_file).resolve() if args.report_file else run_root / "run_receipt.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
