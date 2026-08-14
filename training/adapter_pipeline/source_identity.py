from __future__ import annotations

import hashlib
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOTS = (
    Path("tanwei_traffic"),
    Path("training/adapter_pipeline"),
)
EXCLUDED_PARTS = {"__pycache__", ".pytest_cache", "data", "artifacts", "reports"}
EXCLUDED_SUFFIXES = {".md", ".pyc", ".pyo"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_artifact_hashes(root: Path = REPO_ROOT) -> dict[str, str]:
    files: list[Path] = []
    for relative_root in SOURCE_ROOTS:
        source_root = root / relative_root
        if not source_root.is_dir():
            raise FileNotFoundError(source_root)
        for path in source_root.rglob("*"):
            relative_inside = path.relative_to(source_root)
            if not path.is_file():
                continue
            if set(relative_inside.parts) & EXCLUDED_PARTS:
                continue
            if path.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            files.append(path)
    return {
        path.relative_to(root).as_posix(): _sha256_file(path)
        for path in sorted(files, key=lambda item: item.relative_to(root).as_posix())
    }


def source_identity_sha256(root: Path = REPO_ROOT) -> str:
    hashes = source_artifact_hashes(root)
    return hashlib.sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
