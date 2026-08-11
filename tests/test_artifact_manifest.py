from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from artifact_manifest import (  # noqa: E402
    ArtifactError,
    build_manifest,
    canonical_json,
    sha256_text,
    verify_manifest,
    write_manifest,
)


def _seed_root(tmp_path: Path) -> Path:
    root = tmp_path / "artifact"
    root.mkdir()
    (root / "model.bin").write_bytes(b"model-bytes-v1")
    (root / "notes.txt").write_text("hello\n", encoding="utf-8")
    return root


def test_canonical_hash_independent_of_key_order():
    a = {"b": 1, "a": 2}
    b = {"a": 2, "b": 1}
    assert canonical_json(a) == canonical_json(b)
    assert sha256_text(canonical_json(a)) == sha256_text(canonical_json(b))


def test_build_and_verify_roundtrip(tmp_path: Path):
    root = _seed_root(tmp_path)
    manifest = build_manifest(
        artifact_root=root,
        artifact_type="synthetic-fixture",
        producer="test",
        code_revision="deadbeef",
        content=[
            {"logical_name": "weights", "relative_path": "model.bin"},
            {"logical_name": "notes", "relative_path": "notes.txt"},
        ],
        evidence_refs=[{"source": "fixture", "id": "ce-001"}],
        metadata={"profile": "unit"},
        created_at="2026-01-01T00:00:00Z",
        artifact_id="art-001",
    )
    write_manifest(manifest, root)
    verified = verify_manifest(root)
    assert verified.manifest_sha256 == manifest.manifest_sha256
    assert verified.artifact_id == "art-001"


def test_content_byte_change_fails_verification(tmp_path: Path):
    root = _seed_root(tmp_path)
    manifest = build_manifest(
        artifact_root=root,
        artifact_type="synthetic",
        content=[{"logical_name": "weights", "relative_path": "model.bin"}],
    )
    write_manifest(manifest, root)
    (root / "model.bin").write_bytes(b"model-bytes-v2")
    with pytest.raises(ArtifactError) as exc:
        verify_manifest(root)
    assert exc.value.code == "CONTENT_HASH_MISMATCH"


def test_rejects_absolute_and_traversal_paths(tmp_path: Path):
    root = _seed_root(tmp_path)
    with pytest.raises(ArtifactError) as exc:
        build_manifest(
            artifact_root=root,
            artifact_type="synthetic",
            content=[{"logical_name": "x", "relative_path": "../outside.bin"}],
        )
    assert exc.value.code == "PATH_TRAVERSAL"

    with pytest.raises(ArtifactError) as exc2:
        build_manifest(
            artifact_root=root,
            artifact_type="synthetic",
            content=[{"logical_name": "x", "relative_path": str((tmp_path / "abs.bin").resolve())}],
        )
    assert exc2.value.code == "ABSOLUTE_PATH"


def test_rejects_duplicate_logical_name_and_overwrite(tmp_path: Path):
    root = _seed_root(tmp_path)
    with pytest.raises(ArtifactError) as exc:
        build_manifest(
            artifact_root=root,
            artifact_type="synthetic",
            content=[
                {"logical_name": "weights", "relative_path": "model.bin"},
                {"logical_name": "weights", "relative_path": "notes.txt"},
            ],
        )
    assert exc.value.code == "DUPLICATE_LOGICAL_NAME"

    manifest = build_manifest(
        artifact_root=root,
        artifact_type="synthetic",
        content=[{"logical_name": "weights", "relative_path": "model.bin"}],
    )
    write_manifest(manifest, root)
    with pytest.raises(ArtifactError) as exc2:
        write_manifest(manifest, root)
    assert exc2.value.code == "MANIFEST_EXISTS"


def test_rejects_denied_metadata_and_missing_parent_when_indexed(tmp_path: Path):
    root = _seed_root(tmp_path)
    with pytest.raises(ArtifactError) as exc:
        build_manifest(
            artifact_root=root,
            artifact_type="synthetic",
            content=[{"logical_name": "weights", "relative_path": "model.bin"}],
            metadata={"api_key": "secret"},
        )
    assert exc.value.code == "DENIED_METADATA"

    manifest = build_manifest(
        artifact_root=root,
        artifact_type="synthetic",
        content=[{"logical_name": "weights", "relative_path": "model.bin"}],
        parents=[{"artifact_id": "parent-1", "manifest_sha256": "abc"}],
    )
    write_manifest(manifest, root)
    with pytest.raises(ArtifactError) as exc2:
        verify_manifest(root, parent_manifests={"other": "xyz"})
    assert exc2.value.code == "MISSING_PARENT"


def test_windows_separator_normalized(tmp_path: Path):
    root = _seed_root(tmp_path)
    sub = root / "nested"
    sub.mkdir()
    (sub / "file.bin").write_bytes(b"x")
    manifest = build_manifest(
        artifact_root=root,
        artifact_type="synthetic",
        content=[{"logical_name": "nested", "relative_path": "nested\\file.bin"}],
    )
    assert manifest.content[0].relative_path == "nested/file.bin"


def test_rejects_symlink_content(tmp_path: Path):
    """Symlink check must happen *before* resolve(), otherwise an internal
    symlink (staying within root) is silently followed and missed."""
    root = tmp_path / "artifact"
    root.mkdir()
    (root / "real.bin").write_bytes(b"real-content")
    link = root / "link.bin"
    try:
        os.symlink(root / "real.bin", link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported on this platform")
    assert link.is_symlink()  # sanity: raw path is a symlink
    with pytest.raises(ArtifactError) as exc:
        build_manifest(
            artifact_root=root,
            artifact_type="synthetic",
            content=[{"logical_name": "linked", "relative_path": "link.bin"}],
        )
    assert exc.value.code == "SYMLINK_FORBIDDEN"


def test_cli_help_runs():
    import subprocess

    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_artifact_manifest.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Verify an offline artifact manifest" in result.stdout
