from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone verification for a Tanwei ModelScope bundle.")
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    bundle = Path(args.bundle).resolve()
    actual_bundle_hash = _sha256(bundle)
    if args.expected_sha256 and actual_bundle_hash != args.expected_sha256.lower():
        raise ValueError("Bundle SHA256 differs from the expected transfer hash")

    with tarfile.open(bundle, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(names) != len(set(names)):
            raise ValueError("Bundle contains duplicate paths")
        unsafe = [
            member.name
            for member in members
            if PurePosixPath(member.name).is_absolute()
            or ".." in PurePosixPath(member.name).parts
            or not member.isfile()
            or member.issym()
            or member.islnk()
        ]
        if unsafe:
            raise ValueError(f"Bundle contains unsafe members: {unsafe}")
        manifest_file = archive.extractfile("modelscope-code-bundle-manifest.json")
        if manifest_file is None:
            raise ValueError("Bundle manifest is missing")
        manifest = json.load(manifest_file)
        entries = manifest.get("files", [])
        expected_names = {"modelscope-code-bundle-manifest.json", *(entry["path"] for entry in entries)}
        if set(names) != expected_names or len(entries) != manifest.get("file_count"):
            raise ValueError("Archive members differ from the embedded manifest")
        failures = []
        for entry in entries:
            payload_file = archive.extractfile(entry["path"])
            if payload_file is None:
                failures.append(entry["path"])
                continue
            payload = payload_file.read()
            if len(payload) != entry["size_bytes"] or hashlib.sha256(payload).hexdigest() != entry["sha256"]:
                failures.append(entry["path"])
        if failures:
            raise ValueError(f"Bundle content hash/size mismatch: {failures}")
    print(
        json.dumps(
            {
                "status": "passed",
                "bundle_type": manifest["bundle_type"],
                "bundle_sha256": actual_bundle_hash,
                "file_count": manifest["file_count"],
                "external_requirements": manifest.get("external_requirements", []),
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
