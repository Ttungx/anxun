from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

def _discover_root() -> Path:
    here = Path(__file__).resolve()
    for candidate in (here.parents[3], here.parents[1], Path("/app"), Path.cwd()):
        if (candidate / "scripts" / "artifact_manifest.py").is_file() or (candidate / "tanwei_traffic").is_dir():
            return candidate
    return here.parents[3]


ROOT = _discover_root()
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from artifact_manifest import ArtifactError, sha256_file, verify_manifest  # noqa: E402

from .config import (
    EXPECTED_OBSERVATION_SCHEMA,
    EXPECTED_PACKAGE_ID,
    EXPECTED_TASK_ID,
    EXPECTED_VIEW_VERSION,
)


class PackageVerificationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class VerifiedPackage:
    package_id: str
    manifest_digest: str
    task_id: str
    labels: tuple[str, ...]
    view_version: str
    observation_schema: str
    adapter_task_type: str
    default_enabled: bool
    production_claim: bool
    current_model_service_compatible: bool
    package_dir: Path
    adapter_dir: Path
    capability: dict[str, Any]


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise PackageVerificationError("INVALID_JSON", f"{path.name} must be a JSON object")
    return payload


def verify_seqcls_package(
    package_dir: str | Path,
    *,
    expected_package_id: str = EXPECTED_PACKAGE_ID,
    check_live_view_identity: bool = True,
) -> VerifiedPackage:
    root = Path(package_dir).resolve()
    if not root.is_dir():
        raise PackageVerificationError("PACKAGE_MISSING", f"package directory missing: {root}")

    try:
        manifest = verify_manifest(root)
    except ArtifactError as exc:
        raise PackageVerificationError(exc.code, exc.message) from exc

    if manifest.artifact_id != expected_package_id:
        raise PackageVerificationError(
            "PACKAGE_ID_MISMATCH",
            f"manifest artifact_id {manifest.artifact_id!r} != {expected_package_id!r}",
        )

    capability_path = root / "capability.json"
    task_path = root / "contracts" / "task.json"
    adapter_dir = root / "adapter"
    if not capability_path.is_file():
        raise PackageVerificationError("CAPABILITY_MISSING", "capability.json is required")
    if not task_path.is_file():
        raise PackageVerificationError("TASK_MISSING", "contracts/task.json is required")
    if not adapter_dir.is_dir():
        raise PackageVerificationError("ADAPTER_MISSING", "adapter/ is required")

    capability = _read_json(capability_path)
    task = _read_json(task_path)
    if capability.get("package_id") != expected_package_id:
        raise PackageVerificationError(
            "PACKAGE_ID_MISMATCH",
            f"capability package_id {capability.get('package_id')!r} != {expected_package_id!r}",
        )

    adapter_raw = capability.get("adapter")
    observation_raw = capability.get("observation")
    promotion_raw = capability.get("promotion")
    runtime_raw = capability.get("runtime")
    adapter_meta: dict[str, Any] = adapter_raw if isinstance(adapter_raw, dict) else {}
    observation: dict[str, Any] = observation_raw if isinstance(observation_raw, dict) else {}
    promotion: dict[str, Any] = promotion_raw if isinstance(promotion_raw, dict) else {}
    runtime: dict[str, Any] = runtime_raw if isinstance(runtime_raw, dict) else {}

    if adapter_meta.get("task_type") != "SEQ_CLS":
        raise PackageVerificationError("TASK_TYPE_MISMATCH", "adapter.task_type must be SEQ_CLS")
    if observation.get("schema") != EXPECTED_OBSERVATION_SCHEMA:
        raise PackageVerificationError("VIEW_MISMATCH", "observation.schema mismatch")
    if observation.get("view") != EXPECTED_VIEW_VERSION:
        raise PackageVerificationError("VIEW_MISMATCH", "observation.view mismatch")
    if promotion.get("default_enabled") is not False:
        raise PackageVerificationError("DEFAULT_ENABLED", "package must be default-disabled")
    if promotion.get("production_claim") is not False:
        raise PackageVerificationError("PRODUCTION_CLAIM", "package must not claim production")
    if runtime.get("current_model_service_compatible") is not False:
        raise PackageVerificationError(
            "RUNTIME_INCOMPATIBLE",
            "SEQ_CLS package must not claim CausalLM runtime compatibility",
        )

    labels = tuple(str(label) for label in (adapter_meta.get("labels") or task.get("labels") or ()))
    task_id = str(adapter_meta.get("task_id") or task.get("task_id") or "")
    if not labels:
        raise PackageVerificationError("LABELS_MISSING", "package labels are required")
    if task_id != EXPECTED_TASK_ID:
        raise PackageVerificationError("TASK_ID_MISMATCH", f"task_id {task_id!r} != {EXPECTED_TASK_ID!r}")
    if list(task.get("labels") or []) != list(labels):
        raise PackageVerificationError("ONTOLOGY_MISMATCH", "task.json labels drift from capability")

    adapter_config_path = adapter_dir / "adapter_config.json"
    if adapter_config_path.is_file():
        adapter_config = _read_json(adapter_config_path)
        if adapter_config.get("task_type") != "SEQ_CLS":
            raise PackageVerificationError("ADAPTER_TASK_TYPE", "adapter_config.task_type must be SEQ_CLS")

    if check_live_view_identity:
        live_view = ROOT / "tanwei_traffic" / "views.py"
        live_schema = ROOT / "tanwei_traffic" / "schema.py"
        declared_view = observation.get("view_impl_sha256")
        declared_schema = observation.get("schema_impl_sha256")
        if declared_view and live_view.is_file() and sha256_file(live_view) != declared_view:
            raise PackageVerificationError("VIEW_IDENTITY_DRIFT", "live tanwei_traffic.views.py hash drifted")
        if declared_schema and live_schema.is_file() and sha256_file(live_schema) != declared_schema:
            raise PackageVerificationError("SCHEMA_IDENTITY_DRIFT", "live tanwei_traffic.schema.py hash drifted")

    return VerifiedPackage(
        package_id=expected_package_id,
        manifest_digest=manifest.manifest_sha256,
        task_id=task_id,
        labels=labels,
        view_version=str(observation.get("view")),
        observation_schema=str(observation.get("schema")),
        adapter_task_type="SEQ_CLS",
        default_enabled=False,
        production_claim=False,
        current_model_service_compatible=False,
        package_dir=root,
        adapter_dir=adapter_dir,
        capability=capability,
    )
