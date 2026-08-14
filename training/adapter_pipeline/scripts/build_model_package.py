#!/usr/bin/env python3
"""Build an immutable, default-disabled MiniCPM discriminative ModelPackage."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from artifact_manifest import build_manifest, write_manifest  # noqa: E402
from training.adapter_pipeline.trainer import (  # noqa: E402
    EXPECTED_BASE_CONFIG_SHA256,
    EXPECTED_BASE_IDENTITY_SHA256,
    sha256_file,
)


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _revision() -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=False
    )
    return result.stdout.strip() or None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--trainer-profile", required=True)
    parser.add_argument("--dataset-manifest", required=True)
    args = parser.parse_args()

    source = Path(args.source_root).resolve()
    adapter = source / "adapter_initial"
    output = Path(args.output_dir).resolve()
    if output.exists() and any(output.iterdir()):
        raise RuntimeError(f"Refusing to overwrite non-empty package: {output}")
    output.mkdir(parents=True, exist_ok=True)

    task_path = Path(args.task_config).resolve()
    profile_path = Path(args.trainer_profile).resolve()
    dataset_path = Path(args.dataset_manifest).resolve()
    evaluation_path = source / "full-test-evaluation.json"
    metadata_path = adapter / "classification_adapter.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))

    expected = {
        adapter / "adapter_model.safetensors": evaluation["adapter_weights_sha256"],
        adapter / "adapter_config.json": evaluation["adapter_config_sha256"],
        metadata_path: evaluation["artifact_metadata_sha256"],
        task_path: metadata["task_config_sha256"],
        profile_path: metadata["profile_sha256"],
        dataset_path: metadata["dataset_manifest_sha256"],
    }
    for path, digest in expected.items():
        if not path.is_file() or sha256_file(path) != digest:
            raise RuntimeError(f"Identity mismatch: {path}")
    if metadata["base_config_sha256"] != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("Adapter base config identity is not the pinned MiniCPM5-1B base")

    files = {
        "adapter_config": (adapter / "adapter_config.json", output / "adapter/adapter_config.json"),
        "adapter_weights": (adapter / "adapter_model.safetensors", output / "adapter/adapter_model.safetensors"),
        "adapter_metadata": (metadata_path, output / "adapter/classification_adapter.json"),
        "initializer_report": (adapter / "initializer_report.json", output / "evidence/initializer_report.json"),
        "full_test_evaluation": (evaluation_path, output / "evidence/full-test-evaluation.json"),
        "task_config": (task_path, output / "contracts/task.json"),
        "trainer_profile": (profile_path, output / "contracts/trainer-profile.json"),
        "dataset_manifest": (dataset_path, output / "evidence/dataset-manifest.json"),
        "environment_requirements": (ROOT / "training/requirements.txt", output / "contracts/environment-requirements.txt"),
        "observation_schema_impl": (ROOT / "tanwei_traffic/schema.py", output / "contracts/tanwei_traffic/schema.py"),
        "view_impl": (ROOT / "tanwei_traffic/views.py", output / "contracts/tanwei_traffic/views.py"),
        "field_policy_impl": (ROOT / "tanwei_traffic/validation.py", output / "contracts/tanwei_traffic/validation.py"),
    }
    for source_path, target_path in files.values():
        _copy(source_path, target_path)

    capability = {
        "schema_version": "tanwei-model-package-capability/v1",
        "package_id": "minicpm5-1b-ustc-seqcls-v1",
        "base": {
            "model": "openbmb/MiniCPM5-1B",
            "revision": "4e9de7a0778dc1c362e983e6858f0e77542cbdca",
            "config_sha256": EXPECTED_BASE_CONFIG_SHA256,
            "artifact_identity_sha256": EXPECTED_BASE_IDENTITY_SHA256,
            "precision": "bf16",
        },
        "adapter": {
            "task_type": "SEQ_CLS",
            "weights_sha256": evaluation["adapter_weights_sha256"],
            "task_id": metadata["task_id"],
            "labels": metadata["labels"],
            "pooling_contract": metadata["pooling_contract"],
        },
        "observation": {
            "schema": "tanwei.flow-observation/v2",
            "view": "tanwei.llm-render/v1",
            "schema_impl_sha256": sha256_file(ROOT / "tanwei_traffic/schema.py"),
            "view_impl_sha256": sha256_file(ROOT / "tanwei_traffic/views.py"),
            "field_policy_impl_sha256": sha256_file(ROOT / "tanwei_traffic/validation.py"),
        },
        "evaluation": {
            "calibration": "not_established",
            "abstention": "not_enabled",
            "full_test_macro_f1": evaluation["metrics"]["macro_f1"],
            "full_test_benign_false_positive_rate": evaluation["metrics"]["benign_false_positive_rate"],
        },
        "promotion": {
            "decision": "accepted_offline_challenger",
            "evidence_level": "Method-Reproduced",
            "default_enabled": False,
            "production_claim": False,
        },
        "runtime": {
            "current_model_service_compatible": False,
            "required_contract": "task-scoped-sequence-classification",
            "integration_owner": "MS-02",
            "mismatch_policy": "reject_adapter_and_keep_current_stable_path",
        },
        "limitations": [
            "Same-source proxy-group-isolated evaluation only.",
            "Capture-isolated and external holdout evidence are unsupported.",
            "The current OpenAI-compatible generative model service cannot load this SEQ_CLS adapter.",
        ],
    }
    capability_path = output / "capability.json"
    capability_path.write_text(
        json.dumps(capability, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    content = [
        {"logical_name": name, "relative_path": str(target.relative_to(output)).replace("\\", "/")}
        for name, (_, target) in files.items()
    ]
    content.append({"logical_name": "capability", "relative_path": "capability.json"})
    manifest = build_manifest(
        artifact_root=output,
        artifact_type="tanwei-model-package",
        artifact_id="minicpm5-1b-ustc-seqcls-v1",
        producer="training.adapter_pipeline.scripts.build_model_package",
        code_revision=_revision(),
        content=content,
        evidence_refs=[
            {"kind": "validation", "ref": "docs/exec-plans/validation/01-edge-model-baseline.md"}
        ],
        metadata={
            "task_id": metadata["task_id"],
            "default_enabled": False,
            "decision": "accepted_offline_challenger",
            "evidence_level": "Method-Reproduced",
        },
    )
    manifest_path = write_manifest(manifest, output)
    print(json.dumps({"package": str(output), "manifest": str(manifest_path), "manifest_sha256": manifest.manifest_sha256}, ensure_ascii=False))


if __name__ == "__main__":
    main()
