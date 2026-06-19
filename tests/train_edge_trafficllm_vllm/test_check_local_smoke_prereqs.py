from __future__ import annotations

from importlib import import_module
from pathlib import Path
import sys

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = REPO_ROOT / "training/train/edge_trafficllm_vllm"
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))


def _reload_module():
    sys.modules.pop("scripts.check_local_smoke_prereqs", None)
    return import_module("scripts.check_local_smoke_prereqs")


def _configure_existing_assets(module, tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    dataset_root = tmp_path / "TrafficLLM_Datasets"
    base_model_path = tmp_path / "qwen3.5-0.8b"
    stage1_adapter_path = tmp_path / "qwen3.5-traffic-instruction-smoke"
    dataset_root.mkdir()
    base_model_path.mkdir()
    stage1_adapter_path.mkdir()
    monkeypatch.setattr(module, "DEFAULT_DATASET_ROOT", dataset_root)
    monkeypatch.setattr(module, "DEFAULT_BASE_MODEL_PATH", base_model_path)
    monkeypatch.setattr(module, "DEFAULT_STAGE1_ADAPTER_PATH", stage1_adapter_path)
    return dataset_root, base_model_path, stage1_adapter_path


def test_main_passes_when_packages_and_assets_exist(tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture[str]):
    module = _reload_module()
    dataset_root, base_model_path, stage1_adapter_path = _configure_existing_assets(module, tmp_path, monkeypatch)

    monkeypatch.setattr(module.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(module, "import_module", lambda name: object(), raising=False)
    monkeypatch.setattr(
        module,
        "_load_transformers_auto_classes",
        lambda: (
            type("FakeAutoConfig", (), {"from_pretrained": staticmethod(lambda *args, **kwargs: object())}),
            type("FakeAutoTokenizer", (), {"from_pretrained": staticmethod(lambda *args, **kwargs: object())}),
        ),
    )
    monkeypatch.setattr(sys, "argv", ["check_local_smoke_prereqs.py"])

    with pytest.raises(SystemExit) as excinfo:
        module.main()

    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert "Local training preflight: PASS" in output
    assert "[PASS] python package torch" in output
    assert f"[PASS] dataset mirror {dataset_root}" in output
    assert f"[PASS] base model {base_model_path}" in output
    assert f"[PASS] stage1 adapter {stage1_adapter_path}" in output
    assert f"[PASS] base model compatibility {base_model_path}" in output


def test_default_asset_paths_use_shared_repo_root_when_running_from_worktree():
    module = _reload_module()
    expected_root = module.REPO_ROOT.parent.parent if module.REPO_ROOT.parent.name == ".worktrees" else module.REPO_ROOT

    assert module.DEFAULT_DATASET_ROOT == expected_root / "training/train/TrafficLLM_Datasets"
    assert module.DEFAULT_BASE_MODEL_PATH == expected_root / "training/train/qwen3.5-0.8b"
    assert (
        module.DEFAULT_STAGE1_ADAPTER_PATH
        == expected_root / "training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke"
    )


def test_main_fails_when_packages_or_assets_are_missing(tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture[str]):
    module = _reload_module()
    dataset_root = tmp_path / "TrafficLLM_Datasets"
    base_model_path = tmp_path / "qwen3.5-0.8b"
    stage1_adapter_path = tmp_path / "qwen3.5-traffic-instruction-smoke"
    base_model_path.mkdir()

    missing_packages = set(module.REQUIRED_PACKAGES[-2:])

    def fake_find_spec(name: str):
        return None if name in missing_packages else object()

    monkeypatch.setattr(module, "DEFAULT_DATASET_ROOT", dataset_root)
    monkeypatch.setattr(module, "DEFAULT_BASE_MODEL_PATH", base_model_path)
    monkeypatch.setattr(module, "DEFAULT_STAGE1_ADAPTER_PATH", stage1_adapter_path)
    monkeypatch.setattr(module.importlib.util, "find_spec", fake_find_spec)
    monkeypatch.setattr(module, "import_module", lambda name: object(), raising=False)
    monkeypatch.setattr(
        module,
        "_load_transformers_auto_classes",
        lambda: (
            type("FakeAutoConfig", (), {"from_pretrained": staticmethod(lambda *args, **kwargs: object())}),
            type("FakeAutoTokenizer", (), {"from_pretrained": staticmethod(lambda *args, **kwargs: object())}),
        ),
    )
    monkeypatch.setattr(sys, "argv", ["check_local_smoke_prereqs.py"])

    with pytest.raises(SystemExit) as excinfo:
        module.main()

    assert excinfo.value.code == 1
    output = capsys.readouterr().out
    assert "Local training preflight: FAIL" in output
    for package_name in missing_packages:
        assert f"[FAIL] python package {package_name}" in output
    assert f"[FAIL] dataset mirror {dataset_root}" in output
    assert f"[PASS] base model {base_model_path}" in output
    assert f"[FAIL] stage1 adapter {stage1_adapter_path}" in output
    assert f"Missing prerequisites: {len(missing_packages) + 2}" in output


def test_collect_prereq_results_reports_transformers_model_compatibility_failure(
    tmp_path: Path,
    monkeypatch,
):
    module = _reload_module()
    dataset_root, base_model_path, stage1_adapter_path = _configure_existing_assets(module, tmp_path, monkeypatch)

    class FakeAutoConfig:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            raise ValueError("The checkpoint uses model type `qwen3_5` which this Transformers build does not recognize.")

    class FakeAutoTokenizer:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            return object()

    monkeypatch.setattr(module.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(module, "import_module", lambda name: object(), raising=False)
    monkeypatch.setattr(
        module,
        "_load_transformers_auto_classes",
        lambda: (FakeAutoConfig, FakeAutoTokenizer),
    )

    results = module.collect_prereq_results(
        dataset_root=dataset_root,
        base_model_path=base_model_path,
        stage1_adapter_path=stage1_adapter_path,
    )

    compatibility_result = next(result for result in results if result.label.startswith("base model compatibility"))
    assert compatibility_result.ok is False
    assert str(base_model_path) in compatibility_result.label
    assert "qwen3_5" in compatibility_result.detail


def test_collect_prereq_results_skips_compatibility_probe_when_transformers_missing(
    tmp_path: Path,
    monkeypatch,
):
    module = _reload_module()
    dataset_root, base_model_path, stage1_adapter_path = _configure_existing_assets(module, tmp_path, monkeypatch)

    def fake_find_spec(name: str):
        return None if name == "transformers" else object()

    monkeypatch.setattr(module.importlib.util, "find_spec", fake_find_spec)
    monkeypatch.setattr(module, "import_module", lambda name: object(), raising=False)

    results = module.collect_prereq_results(
        dataset_root=dataset_root,
        base_model_path=base_model_path,
        stage1_adapter_path=stage1_adapter_path,
    )

    assert all(not result.label.startswith("base model compatibility") for result in results)


def test_check_python_package_requires_successful_import(monkeypatch):
    module = _reload_module()

    monkeypatch.setattr(module.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(
        module,
        "import_module",
        lambda name: (_ for _ in ()).throw(ImportError("broken install")),
        raising=False,
    )

    result = module._check_python_package("transformers")

    assert result.ok is False
    assert result.label == "python package transformers"
    assert result.detail == "broken install"


def test_main_fails_cleanly_for_malformed_service_url(
    tmp_path: Path,
    monkeypatch,
    capsys: pytest.CaptureFixture[str],
):
    module = _reload_module()
    _configure_existing_assets(module, tmp_path, monkeypatch)

    monkeypatch.setattr(module, "REQUIRED_PACKAGES", ())
    monkeypatch.setattr(module.importlib.util, "find_spec", lambda name: None if name == "transformers" else object())
    monkeypatch.setattr(sys, "argv", ["check_local_smoke_prereqs.py", "--service-url", "http://127.0.0.1:notaport"])

    with pytest.raises(SystemExit) as excinfo:
        module.main()

    assert excinfo.value.code == 1
    output = capsys.readouterr().out
    assert "Local training preflight: FAIL" in output
    assert "[FAIL] model service http://127.0.0.1:notaport" in output
    assert "Missing prerequisites: 1" in output


def test_main_fails_cleanly_for_invalid_service_timeout(
    tmp_path: Path,
    monkeypatch,
    capsys: pytest.CaptureFixture[str],
):
    module = _reload_module()
    _configure_existing_assets(module, tmp_path, monkeypatch)

    monkeypatch.setattr(module, "REQUIRED_PACKAGES", ())
    monkeypatch.setattr(module.importlib.util, "find_spec", lambda name: None if name == "transformers" else object())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "check_local_smoke_prereqs.py",
            "--service-url",
            "http://127.0.0.1:8090",
            "--service-timeout",
            "-1",
        ],
    )

    with pytest.raises(SystemExit) as excinfo:
        module.main()

    assert excinfo.value.code == 1
    output = capsys.readouterr().out
    assert "Local training preflight: FAIL" in output
    assert "[FAIL] model service http://127.0.0.1:8090" in output
    assert "timeout" in output.lower()
    assert "Missing prerequisites: 1" in output


def test_check_service_url_rejects_zero_timeout(monkeypatch):
    module = _reload_module()

    monkeypatch.setattr(
        module.socket,
        "create_connection",
        lambda *args, **kwargs: pytest.fail("create_connection should not be called for invalid timeouts"),
    )

    result = module._check_service_url("http://127.0.0.1:8090", 0)

    assert result.ok is False
    assert result.label == "model service http://127.0.0.1:8090"
    assert result.detail == "invalid timeout 0; expected a positive number"
