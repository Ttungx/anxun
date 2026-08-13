from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from artifact_manifest import build_manifest, write_manifest

EXPECTED_PACKAGE_ID = "minicpm5-1b-ustc-seqcls-v1"
EXPECTED_TASK_ID = "encrypted-malware-traffic/v1"
LABELS = ["BitTorrent", "Gmail", "Miuref", "Tinba"]


def write_seqcls_package(
    root: Path,
    *,
    package_id: str = EXPECTED_PACKAGE_ID,
    default_enabled: bool = False,
) -> Path:
    adapter = root / "adapter"
    contracts = root / "contracts"
    adapter.mkdir(parents=True)
    contracts.mkdir(parents=True)
    capability = {
        "schema_version": "tanwei-model-package-capability/v1",
        "package_id": package_id,
        "adapter": {
            "task_type": "SEQ_CLS",
            "task_id": EXPECTED_TASK_ID,
            "labels": LABELS,
        },
        "observation": {
            "schema": "tanwei.flow-observation/v2",
            "view": "tanwei.llm-render/v1",
        },
        "promotion": {
            "default_enabled": default_enabled,
            "production_claim": False,
        },
        "runtime": {
            "current_model_service_compatible": False,
        },
    }
    (root / "capability.json").write_text(json.dumps(capability), encoding="utf-8")
    (contracts / "task.json").write_text(
        json.dumps({"task_id": EXPECTED_TASK_ID, "labels": LABELS}),
        encoding="utf-8",
    )
    (adapter / "adapter_config.json").write_text(json.dumps({"task_type": "SEQ_CLS"}), encoding="utf-8")
    (adapter / "adapter_model.safetensors").write_bytes(b"not-a-real-adapter")
    manifest = build_manifest(
        artifact_root=root,
        artifact_type="tanwei-model-package",
        artifact_id=package_id,
        content=[
            {"logical_name": "capability", "relative_path": "capability.json"},
            {"logical_name": "task_config", "relative_path": "contracts/task.json"},
            {"logical_name": "adapter_config", "relative_path": "adapter/adapter_config.json"},
            {"logical_name": "adapter_weights", "relative_path": "adapter/adapter_model.safetensors"},
        ],
        metadata={"default_enabled": False},
    )
    write_manifest(manifest, root)
    return root


def sample_observation(task_id: str = EXPECTED_TASK_ID) -> dict:
    return {
        "schema_version": "tanwei.flow-observation/v2",
        "sample_id": "a" * 64,
        "task_id": task_id,
        "source_dataset": "edge-live",
        "source_label": "unknown",
        "label_provenance": "runtime-unlabeled",
        "capture_identity_kind": "unavailable",
        "capture_identity": None,
        "flow_identity": "b" * 64,
        "flow_header": {
            "l4_protocol": "TCP",
            "originator_role": "unknown",
            "packet_count": 2,
            "total_bytes": 120,
            "duration_us": 1000,
            "truncated": False,
            "truncation_reason": None,
        },
        "packets": [
            {"index": 0, "direction": "o2r", "frame_length": 60, "delta_us": 0},
            {"index": 1, "direction": "r2o", "frame_length": 60, "delta_us": 1000},
        ],
        "protocol_facts": [],
        "missing_fields": ["capture_identity"],
    }
