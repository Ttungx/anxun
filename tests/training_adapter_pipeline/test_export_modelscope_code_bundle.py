import hashlib
import json
from pathlib import Path
import tarfile

from training.adapter_pipeline.scripts.export_modelscope_code_bundle import (
    collect_bundle_files,
    export_bundle,
)


def test_bundle_file_set_excludes_models_data_reports_and_caches() -> None:
    paths = [path.as_posix() for path in collect_bundle_files(Path.cwd())]

    assert any(path.endswith("training/adapter_pipeline/scripts/modelscope_train.py") for path in paths)
    assert any(path.endswith("training/adapter_pipeline/scripts/validate_run_receipt.py") for path in paths)
    assert any(path.endswith("tanwei_traffic/schema.py") for path in paths)
    assert any(path.endswith("scripts/verify_modelscope_bundle.py") for path in paths)
    assert not any("MiniCPM5-1B" in path for path in paths)
    assert not any("adapter_pipeline/data/" in path for path in paths)
    assert not any("adapter_pipeline/reports/" in path for path in paths)
    assert not any("__pycache__" in path for path in paths)


def test_exported_bundle_is_deterministic_and_self_describing(tmp_path: Path) -> None:
    first, first_hash = export_bundle(tmp_path / "first.tar.gz", root=Path.cwd())
    second, second_hash = export_bundle(tmp_path / "second.tar.gz", root=Path.cwd())

    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()
    assert first_hash.read_text(encoding="utf-8").split()[0] == hashlib.sha256(first.read_bytes()).hexdigest()
    assert b"\r\n" not in first_hash.read_bytes()
    assert second_hash.exists()
    assert (tmp_path / "verify_modelscope_bundle.py").is_file()
    with tarfile.open(first, "r:gz") as archive:
        names = archive.getnames()
        manifest = json.load(archive.extractfile("modelscope-code-bundle-manifest.json"))
    assert "training/adapter_pipeline/scripts/modelscope_train.py" in names
    assert manifest["schema_version"] == "tanwei-modelscope-code-bundle/v1"
    assert manifest["bundle_type"] == "code-only"
    assert manifest["file_count"] + 1 == len(names)


def test_pilot_ready_bundle_includes_only_frozen_pilot_snapshot(tmp_path: Path) -> None:
    bundle, _ = export_bundle(
        tmp_path / "pilot.tar.gz",
        root=Path.cwd(),
        include_pilot_snapshot=True,
    )

    with tarfile.open(bundle, "r:gz") as archive:
        names = archive.getnames()
        manifest = json.load(archive.extractfile("modelscope-code-bundle-manifest.json"))
    assert manifest["bundle_type"] == "pilot-ready"
    for name in ("manifest.json", "train.jsonl", "validation.jsonl", "test.jsonl"):
        assert f"training/adapter_pipeline/data/ustc_e0_local/{name}" in names
    assert not any("adapter_pipeline/data/ustc_candidate_full" in name for name in names)
    assert not any("MiniCPM5-1B" in name for name in names)
    assert (tmp_path / "verify_modelscope_bundle.py").is_file()
