from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_member_name(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts


def verify_bundle(bundle: Path) -> dict[str, Any]:
    if not bundle.is_file():
        raise FileNotFoundError(bundle)
    with tarfile.open(bundle, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(names) != len(set(names)):
            raise ValueError("Bundle contains duplicate archive paths")
        unsafe = [
            member.name
            for member in members
            if not _safe_member_name(member.name)
            or not member.isfile()
            or member.issym()
            or member.islnk()
        ]
        if unsafe:
            raise ValueError(f"Bundle contains unsafe members: {unsafe}")
        manifest_name = "modelscope-code-bundle-manifest.json"
        if manifest_name not in names:
            raise ValueError("Bundle manifest is missing")
        manifest_file = archive.extractfile(manifest_name)
        if manifest_file is None:
            raise ValueError("Bundle manifest cannot be read")
        manifest = json.load(manifest_file)
        entries = manifest.get("files")
        if not isinstance(entries, list):
            raise ValueError("Bundle manifest files must be a list")
        expected_names = {manifest_name, *(str(entry["path"]) for entry in entries)}
        if set(names) != expected_names:
            raise ValueError("Archive members differ from embedded manifest")
        failures: list[str] = []
        total_bytes = 0
        for entry in entries:
            name = str(entry["path"])
            member = archive.getmember(name)
            extracted = archive.extractfile(member)
            if extracted is None:
                failures.append(name)
                continue
            payload = extracted.read()
            total_bytes += len(payload)
            actual_hash = hashlib.sha256(payload).hexdigest()
            if len(payload) != int(entry["size_bytes"]) or actual_hash != entry["sha256"]:
                failures.append(name)
        if failures:
            raise ValueError(f"Bundle content hash/size mismatch: {failures}")
        if int(manifest.get("file_count", -1)) != len(entries):
            raise ValueError("Bundle manifest file_count mismatch")
    return {
        "schema_version": "tanwei-modelscope-bundle-verification/v1",
        "status": "passed",
        "bundle_type": manifest["bundle_type"],
        "bundle_sha256": sha256_file(bundle),
        "file_count": len(entries),
        "uncompressed_payload_bytes": total_bytes,
        "external_requirements": manifest.get("external_requirements", []),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a ModelScope delivery archive before extraction.")
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--report-file")
    args = parser.parse_args()
    bundle = Path(args.bundle).resolve()
    report = verify_bundle(bundle)
    if args.expected_sha256 and report["bundle_sha256"] != args.expected_sha256.lower():
        raise ValueError(
            f"Bundle SHA256 mismatch: expected {args.expected_sha256.lower()}, "
            f"got {report['bundle_sha256']}"
        )
    if args.report_file:
        output = Path(args.report_file).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
