from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile
from typing import Iterable


REPO_ROOT = Path(__file__).resolve().parents[3]
INCLUDE_PATHS = (
    Path("AGENTS.md"),
    Path("tanwei_traffic"),
    Path("training/__init__.py"),
    Path("training/README.md"),
    Path("training/requirements.txt"),
    Path("training/adapter_pipeline"),
    Path("tests/training_adapter_pipeline"),
    Path("tests/test_tanwei_traffic.py"),
    Path("tests/test_training_workspace_docs.py"),
    Path("docs/README.md"),
    Path("docs/operations/modelscope-a10-training.md"),
    Path("scripts/verify_modelscope_bundle.py"),
)
PILOT_SNAPSHOT_PATHS = (
    Path("training/adapter_pipeline/data/ustc_e0_local/manifest.json"),
    Path("training/adapter_pipeline/data/ustc_e0_local/train.jsonl"),
    Path("training/adapter_pipeline/data/ustc_e0_local/validation.jsonl"),
    Path("training/adapter_pipeline/data/ustc_e0_local/test.jsonl"),
)
EXCLUDED_PARTS = {
    "__pycache__",
    ".pytest_cache",
    "data",
    "artifacts",
    "reports",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_bundle_files(
    root: Path = REPO_ROOT,
    *,
    include_pilot_snapshot: bool = False,
) -> list[Path]:
    files: set[Path] = set()
    for relative in INCLUDE_PATHS:
        path = root / relative
        if path.is_file():
            files.add(path)
            continue
        if not path.is_dir():
            raise FileNotFoundError(path)
        for candidate in path.rglob("*"):
            local = candidate.relative_to(root)
            relative_inside_root = candidate.relative_to(path)
            if not candidate.is_file():
                continue
            if set(relative_inside_root.parts) & EXCLUDED_PARTS:
                continue
            if candidate.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            files.add(root / local)
    if include_pilot_snapshot:
        for relative in PILOT_SNAPSHOT_PATHS:
            path = root / relative
            if not path.is_file():
                raise FileNotFoundError(path)
            files.add(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())


def build_manifest(
    files: Iterable[Path],
    *,
    root: Path = REPO_ROOT,
    include_pilot_snapshot: bool = False,
) -> dict[str, object]:
    entries = []
    for path in files:
        entries.append(
            {
                "path": path.relative_to(root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return {
        "schema_version": "tanwei-modelscope-code-bundle/v1",
        "bundle_type": "pilot-ready" if include_pilot_snapshot else "code-only",
        "file_count": len(entries),
        "files": entries,
        "external_requirements": [
            "training/MiniCPM5-1B",
            *([] if include_pilot_snapshot else ["training/adapter_pipeline/data/ustc_e0_local"]),
        ],
        "excluded_assets": [
            "training/trafficllm_raw_data",
            "training/adapter_pipeline/artifacts",
            "training/adapter_pipeline/reports",
            *([] if include_pilot_snapshot else ["training/adapter_pipeline/data"]),
        ],
    }


def _tar_bytes(files: list[Path], manifest: dict[str, object], *, root: Path) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for path in files:
            relative = path.relative_to(root).as_posix()
            info = archive.gettarinfo(str(path), arcname=relative)
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            with path.open("rb") as handle:
                archive.addfile(info, handle)
        payload = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
        info = tarfile.TarInfo("modelscope-code-bundle-manifest.json")
        info.size = len(payload)
        info.mode = 0o644
        info.mtime = 0
        archive.addfile(info, io.BytesIO(payload))
    return output.getvalue()


def export_bundle(
    output_path: Path,
    *,
    root: Path = REPO_ROOT,
    include_pilot_snapshot: bool = False,
) -> tuple[Path, Path]:
    files = collect_bundle_files(root, include_pilot_snapshot=include_pilot_snapshot)
    manifest = build_manifest(
        files,
        root=root,
        include_pilot_snapshot=include_pilot_snapshot,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            compressed.write(_tar_bytes(files, manifest, root=root))
    sidecar = output_path.with_suffix(output_path.suffix + ".sha256")
    with sidecar.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{sha256_file(output_path)}  {output_path.name}\n")
    standalone_verifier = root / "scripts" / "verify_modelscope_bundle.py"
    if not standalone_verifier.is_file():
        raise FileNotFoundError(standalone_verifier)
    shutil.copy2(standalone_verifier, output_path.parent / standalone_verifier.name)
    return output_path, sidecar


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a deterministic ModelScope training code update bundle.")
    parser.add_argument("--output", required=True)
    parser.add_argument("--include-pilot-snapshot", action="store_true")
    args = parser.parse_args()
    bundle, sidecar = export_bundle(
        Path(args.output).resolve(),
        include_pilot_snapshot=args.include_pilot_snapshot,
    )
    print(bundle)
    print(sidecar)


if __name__ == "__main__":
    main()
