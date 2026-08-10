#!/usr/bin/env python3
"""CLI for offline artifact manifest verification (FND-04)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running as `python scripts/verify_artifact_manifest.py` from repo root.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from artifact_manifest import ArtifactError, verify_manifest  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify an offline artifact manifest")
    parser.add_argument("artifact_root", nargs="?", help="Directory containing manifest.json and content")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON result")
    args = parser.parse_args(argv)

    if not args.artifact_root:
        parser.print_help()
        return 2

    try:
        manifest = verify_manifest(args.artifact_root)
    except ArtifactError as exc:
        payload = {"ok": False, "error_code": exc.code, "message": exc.message}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print(f"FAIL [{exc.code}] {exc.message}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        payload = {"ok": False, "error_code": "UNEXPECTED", "message": str(exc)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print(f"FAIL [UNEXPECTED] {exc}", file=sys.stderr)
        return 1

    payload = {
        "ok": True,
        "artifact_id": manifest.artifact_id,
        "artifact_type": manifest.artifact_type,
        "manifest_sha256": manifest.manifest_sha256,
        "content_count": len(manifest.content),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(
            f"OK artifact_id={manifest.artifact_id} "
            f"sha256={manifest.manifest_sha256} content={len(manifest.content)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
