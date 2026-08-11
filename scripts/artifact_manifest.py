"""FND-04 offline immutable artifact manifest primitives.

Root-level offline library — not imported by Edge/Central runtime hot paths.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = "artifact-manifest/v1"
MANIFEST_FILENAME = "manifest.json"

DENIED_METADATA_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "password",
        "secret",
        "token",
        "raw_prompt",
        "full_prompt",
        "full_response",
        "pcap",
        "payload",
        "payload_hex",
        "packet_hex",
        "raw_bytes",
        "environ",
        "env",
    }
)
MAX_METADATA_BYTES = 16 * 1024


class ArtifactError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ContentDescriptor:
    logical_name: str
    relative_path: str
    sha256: str
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "logical_name": self.logical_name,
            "relative_path": self.relative_path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
        }


@dataclass
class ParentRef:
    artifact_id: str
    manifest_sha256: str
    relation: str = "derived_from"

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "manifest_sha256": self.manifest_sha256,
            "relation": self.relation,
        }


@dataclass
class ArtifactManifest:
    schema_version: str
    artifact_id: str
    artifact_type: str
    created_at: str
    producer: str
    code_revision: str | None
    content: list[ContentDescriptor] = field(default_factory=list)
    parents: list[ParentRef] = field(default_factory=list)
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    manifest_sha256: str = ""

    def payload_without_hash(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "artifact_id": self.artifact_id,
            "artifact_type": self.artifact_type,
            "created_at": self.created_at,
            "producer": self.producer,
            "code_revision": self.code_revision,
            "content": [item.to_dict() for item in self.content],
            "parents": [item.to_dict() for item in self.parents],
            "evidence_refs": list(self.evidence_refs),
            "metadata": dict(self.metadata),
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.payload_without_hash()
        payload["manifest_sha256"] = self.manifest_sha256
        return payload


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def normalize_relative_path(path_value: str) -> str:
    if not isinstance(path_value, str) or not path_value.strip():
        raise ArtifactError("INVALID_PATH", "relative_path must be a non-empty string")
    raw = path_value.replace("\\", "/").strip()
    if raw.startswith("/") or raw.startswith("\\") or (len(raw) >= 2 and raw[1] == ":"):
        raise ArtifactError("ABSOLUTE_PATH", f"absolute paths are forbidden: {path_value}")
    parts = []
    for part in raw.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ArtifactError("PATH_TRAVERSAL", f"parent traversal forbidden: {path_value}")
        parts.append(part)
    if not parts:
        raise ArtifactError("INVALID_PATH", f"empty relative path: {path_value}")
    return "/".join(parts)


def _resolve_content_path(root: Path, rel: str) -> Path:
    """Resolve a content relative path under *root*, rejecting symlinks and escapes.

    Symlink check happens on the **raw** path before ``resolve()`` —
    ``resolve()`` follows symlinks, so checking the resolved path can miss
    internal symlinks that stay within *root*.
    """
    raw_path = root / Path(*rel.split("/"))
    if raw_path.is_symlink():
        raise ArtifactError("SYMLINK_FORBIDDEN", f"symlink content forbidden: {rel}")
    file_path = raw_path.resolve()
    try:
        file_path.relative_to(root)
    except ValueError as exc:
        raise ArtifactError("PATH_ESCAPE", f"content escapes artifact root: {rel}") from exc
    return file_path


def validate_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    meta = dict(metadata or {})
    encoded = canonical_json(meta).encode("utf-8")
    if len(encoded) > MAX_METADATA_BYTES:
        raise ArtifactError("METADATA_TOO_LARGE", f"metadata exceeds {MAX_METADATA_BYTES} bytes")
    for key in meta:
        normalized = "".join(ch for ch in str(key).lower() if ch.isalnum() or ch == "_")
        if normalized in DENIED_METADATA_KEYS or any(token in normalized for token in ("prompt", "response", "secret", "apikey")):
            raise ArtifactError("DENIED_METADATA", f"metadata key denied: {key}")
    return meta


def build_manifest(
    *,
    artifact_root: str | Path,
    artifact_type: str,
    content: list[dict[str, str]],
    producer: str = "offline",
    code_revision: str | None = None,
    parents: list[dict[str, str]] | None = None,
    evidence_refs: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
    artifact_id: str | None = None,
    created_at: str | None = None,
) -> ArtifactManifest:
    root = Path(artifact_root).resolve()
    if not root.exists() or not root.is_dir():
        raise ArtifactError("ROOT_MISSING", f"artifact root does not exist: {root}")

    descriptors: list[ContentDescriptor] = []
    seen_names: set[str] = set()
    for item in content:
        logical_name = str(item.get("logical_name") or "").strip()
        rel = normalize_relative_path(str(item.get("relative_path") or ""))
        if not logical_name:
            raise ArtifactError("INVALID_CONTENT", "logical_name is required")
        if logical_name in seen_names:
            raise ArtifactError("DUPLICATE_LOGICAL_NAME", f"duplicate logical_name: {logical_name}")
        seen_names.add(logical_name)
        file_path = _resolve_content_path(root, rel)
        if not file_path.is_file():
            raise ArtifactError("MISSING_CONTENT", f"content file missing: {rel}")
        digest, size = sha256_file(file_path)
        descriptors.append(
            ContentDescriptor(
                logical_name=logical_name,
                relative_path=rel,
                sha256=digest,
                size_bytes=size,
            )
        )

    parent_refs: list[ParentRef] = []
    for parent in parents or []:
        parent_id = str(parent.get("artifact_id") or "").strip()
        parent_hash = str(parent.get("manifest_sha256") or "").strip()
        relation = str(parent.get("relation") or "derived_from").strip() or "derived_from"
        if not parent_id or not parent_hash:
            raise ArtifactError("INVALID_PARENT", "parent requires artifact_id and manifest_sha256")
        parent_refs.append(ParentRef(artifact_id=parent_id, manifest_sha256=parent_hash, relation=relation))

    manifest = ArtifactManifest(
        schema_version=SCHEMA_VERSION,
        artifact_id=artifact_id or str(uuid4()),
        artifact_type=str(artifact_type),
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        producer=str(producer),
        code_revision=code_revision,
        content=descriptors,
        parents=parent_refs,
        evidence_refs=list(evidence_refs or []),
        metadata=validate_metadata(metadata),
    )
    manifest.manifest_sha256 = sha256_text(canonical_json(manifest.payload_without_hash()))
    return manifest


def write_manifest(manifest: ArtifactManifest, artifact_root: str | Path) -> Path:
    root = Path(artifact_root).resolve()
    target = root / MANIFEST_FILENAME
    if target.exists():
        raise ArtifactError("MANIFEST_EXISTS", f"refusing to overwrite existing manifest: {target}")

    payload = canonical_json(manifest.to_dict()) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".manifest.", suffix=".tmp", dir=str(root))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return target


def verify_manifest(
    artifact_root: str | Path,
    *,
    parent_manifests: dict[str, str] | None = None,
) -> ArtifactManifest:
    root = Path(artifact_root).resolve()
    manifest_path = root / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise ArtifactError("MANIFEST_MISSING", f"manifest not found: {manifest_path}")

    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ArtifactError("INVALID_MANIFEST", "manifest must be a JSON object")

    expected_hash = str(raw.get("manifest_sha256") or "")
    content_items = []
    for item in raw.get("content") or []:
        content_items.append(
            ContentDescriptor(
                logical_name=str(item["logical_name"]),
                relative_path=normalize_relative_path(str(item["relative_path"])),
                sha256=str(item["sha256"]),
                size_bytes=int(item["size_bytes"]),
            )
        )
    parents = [
        ParentRef(
            artifact_id=str(item["artifact_id"]),
            manifest_sha256=str(item["manifest_sha256"]),
            relation=str(item.get("relation") or "derived_from"),
        )
        for item in (raw.get("parents") or [])
    ]
    manifest = ArtifactManifest(
        schema_version=str(raw.get("schema_version") or ""),
        artifact_id=str(raw.get("artifact_id") or ""),
        artifact_type=str(raw.get("artifact_type") or ""),
        created_at=str(raw.get("created_at") or ""),
        producer=str(raw.get("producer") or ""),
        code_revision=raw.get("code_revision"),
        content=content_items,
        parents=parents,
        evidence_refs=list(raw.get("evidence_refs") or []),
        metadata=validate_metadata(raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}),
        manifest_sha256="",
    )
    computed = sha256_text(canonical_json(manifest.payload_without_hash()))
    if not expected_hash or expected_hash != computed:
        raise ArtifactError("HASH_MISMATCH", "manifest_sha256 does not match canonical payload")
    manifest.manifest_sha256 = computed

    seen_names: set[str] = set()
    for item in manifest.content:
        if item.logical_name in seen_names:
            raise ArtifactError("DUPLICATE_LOGICAL_NAME", f"duplicate logical_name: {item.logical_name}")
        seen_names.add(item.logical_name)
        rel = item.relative_path
        file_path = _resolve_content_path(root, rel)
        if not file_path.is_file():
            raise ArtifactError("MISSING_CONTENT", f"content file missing: {rel}")
        digest, size = sha256_file(file_path)
        if digest != item.sha256:
            raise ArtifactError("CONTENT_HASH_MISMATCH", f"content hash mismatch: {rel}")
        if size != item.size_bytes:
            raise ArtifactError("SIZE_MISMATCH", f"content size mismatch: {rel}")

    parent_index = parent_manifests or {}
    for parent in manifest.parents:
        if parent.artifact_id in parent_index and parent_index[parent.artifact_id] != parent.manifest_sha256:
            raise ArtifactError(
                "PARENT_HASH_MISMATCH",
                f"parent manifest hash mismatch for {parent.artifact_id}",
            )
        # Missing parent descriptor is an error when an index is provided;
        # offline verify of a single artifact may omit parent bodies.
        if parent_index and parent.artifact_id not in parent_index:
            raise ArtifactError("MISSING_PARENT", f"parent descriptor missing: {parent.artifact_id}")

    return manifest
