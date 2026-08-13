from __future__ import annotations

import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVICE_DIR.parents[1]
for path in (SERVICE_DIR / "tests", ROOT, SERVICE_DIR, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.package_verifier import PackageVerificationError, verify_seqcls_package
from package_fixtures import write_seqcls_package


def test_valid_package_verifies(tmp_path: Path) -> None:
    package = write_seqcls_package(tmp_path / "pkg")
    verified = verify_seqcls_package(package)
    assert verified.package_id == "minicpm5-1b-ustc-seqcls-v1"
    assert verified.default_enabled is False
    assert verified.adapter_task_type == "SEQ_CLS"
    assert verified.manifest_digest


def test_missing_package_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(PackageVerificationError, match="missing"):
        verify_seqcls_package(tmp_path / "absent")


def test_content_tamper_fail_closed(tmp_path: Path) -> None:
    package = write_seqcls_package(tmp_path / "pkg")
    (package / "capability.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PackageVerificationError):
        verify_seqcls_package(package)


def test_wrong_package_id_fail_closed(tmp_path: Path) -> None:
    package = write_seqcls_package(tmp_path / "pkg", package_id="other-package")
    with pytest.raises(PackageVerificationError, match="artifact_id"):
        verify_seqcls_package(package)


def test_default_enabled_package_rejected(tmp_path: Path) -> None:
    package = write_seqcls_package(tmp_path / "pkg", default_enabled=True)
    with pytest.raises(PackageVerificationError, match="default-disabled"):
        verify_seqcls_package(package)
