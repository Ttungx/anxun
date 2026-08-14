from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.artifact_manifest import ArtifactError, build_manifest, verify_manifest, write_manifest


def test_model_package_manifest_is_default_disabled_and_tamper_evident(tmp_path: Path) -> None:
    capability = tmp_path / "capability.json"
    capability.write_text(
        json.dumps(
            {
                "promotion": {"default_enabled": False},
                "runtime": {"current_model_service_compatible": False},
            }
        ),
        encoding="utf-8",
    )
    manifest = build_manifest(
        artifact_root=tmp_path,
        artifact_type="tanwei-model-package",
        artifact_id="test-package",
        content=[{"logical_name": "capability", "relative_path": "capability.json"}],
        metadata={"default_enabled": False},
    )
    write_manifest(manifest, tmp_path)

    verified = verify_manifest(tmp_path)
    assert verified.artifact_type == "tanwei-model-package"
    assert verified.metadata["default_enabled"] is False

    capability.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ArtifactError, match="content hash mismatch"):
        verify_manifest(tmp_path)


def test_model_package_scripts_preserve_seqcls_runtime_boundary() -> None:
    builder = Path("training/adapter_pipeline/scripts/build_model_package.py").read_text(encoding="utf-8")
    validator = Path("training/adapter_pipeline/scripts/validate_model_package.py").read_text(encoding="utf-8")

    assert '"default_enabled": False' in builder
    assert '"current_model_service_compatible": False' in builder
    assert '"integration_owner": "MS-02"' in builder
    assert "verify_manifest(package)" in validator
    assert "model.disable_adapter()" in validator
