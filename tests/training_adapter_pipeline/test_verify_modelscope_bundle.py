import io
import json
from pathlib import Path
import tarfile

import pytest

from training.adapter_pipeline.scripts.export_modelscope_code_bundle import export_bundle
from training.adapter_pipeline.scripts.verify_modelscope_bundle import verify_bundle


def test_verifier_accepts_exported_pilot_bundle(tmp_path: Path) -> None:
    bundle, _ = export_bundle(
        tmp_path / "pilot.tar.gz",
        root=Path.cwd(),
        include_pilot_snapshot=True,
    )

    report = verify_bundle(bundle)

    assert report["status"] == "passed"
    assert report["bundle_type"] == "pilot-ready"
    assert report["file_count"] > 0
    assert report["external_requirements"] == ["training/MiniCPM5-1B"]


def test_verifier_rejects_path_traversal_member(tmp_path: Path) -> None:
    bundle = tmp_path / "unsafe.tar.gz"
    with tarfile.open(bundle, "w:gz") as archive:
        payload = b"bad"
        info = tarfile.TarInfo("../escape")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))

    with pytest.raises(ValueError, match="unsafe"):
        verify_bundle(bundle)


def test_verifier_rejects_manifest_content_mismatch(tmp_path: Path) -> None:
    bundle = tmp_path / "mismatch.tar.gz"
    manifest = {
        "schema_version": "tanwei-modelscope-code-bundle/v1",
        "bundle_type": "code-only",
        "file_count": 1,
        "files": [{"path": "file.txt", "size_bytes": 3, "sha256": "0" * 64}],
    }
    with tarfile.open(bundle, "w:gz") as archive:
        payload = b"abc"
        info = tarfile.TarInfo("file.txt")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
        encoded = json.dumps(manifest).encode()
        info = tarfile.TarInfo("modelscope-code-bundle-manifest.json")
        info.size = len(encoded)
        archive.addfile(info, io.BytesIO(encoded))

    with pytest.raises(ValueError, match="hash/size mismatch"):
        verify_bundle(bundle)
