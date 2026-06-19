from __future__ import annotations

import argparse
import importlib.util
from importlib import import_module
import socket
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


REPO_ROOT = Path(__file__).resolve().parents[4]
LOCAL_ASSET_ROOT = REPO_ROOT.parent.parent if REPO_ROOT.parent.name == ".worktrees" else REPO_ROOT
DEFAULT_DATASET_ROOT = (LOCAL_ASSET_ROOT / "training/train/TrafficLLM_Datasets").resolve()
DEFAULT_BASE_MODEL_PATH = LOCAL_ASSET_ROOT / "training/train/qwen3.5-0.8b"
DEFAULT_STAGE1_ADAPTER_PATH = (
    LOCAL_ASSET_ROOT / "training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke"
)
REQUIRED_PACKAGES = ("torch", "transformers", "peft", "datasets", "trl")


@dataclass(frozen=True)
class CheckResult:
    label: str
    ok: bool
    detail: str


def _check_python_package(package_name: str) -> CheckResult:
    spec = importlib.util.find_spec(package_name)
    if spec is None:
        return CheckResult(f"python package {package_name}", False, "not importable")

    try:
        import_module(package_name)
    except Exception as exc:
        detail = str(exc).strip() or exc.__class__.__name__
        return CheckResult(f"python package {package_name}", False, detail)

    return CheckResult(f"python package {package_name}", True, "importable")


def _check_directory(label: str, path: Path) -> CheckResult:
    if path.is_dir():
        return CheckResult(f"{label} {path}", True, "directory exists")
    return CheckResult(f"{label} {path}", False, "missing directory")


def _load_transformers_auto_classes():
    from transformers import AutoConfig, AutoTokenizer

    return AutoConfig, AutoTokenizer


def _check_model_loading_compatibility(base_model_path: Path) -> CheckResult:
    try:
        AutoConfig, AutoTokenizer = _load_transformers_auto_classes()
        AutoConfig.from_pretrained(base_model_path, trust_remote_code=True)
        AutoTokenizer.from_pretrained(base_model_path, trust_remote_code=True)
    except Exception as exc:
        detail = str(exc).strip() or exc.__class__.__name__
        return CheckResult(f"base model compatibility {base_model_path}", False, detail)
    return CheckResult(
        f"base model compatibility {base_model_path}",
        True,
        "config and tokenizer resolved",
    )


def _check_service_url(service_url: str, timeout_seconds: float) -> CheckResult:
    parsed = urlparse(service_url)
    host = parsed.hostname
    if host is None:
        return CheckResult(f"model service {service_url}", False, "invalid URL")

    if timeout_seconds <= 0:
        return CheckResult(
            f"model service {service_url}",
            False,
            f"invalid timeout {timeout_seconds:g}; expected a positive number",
        )

    try:
        port = parsed.port
    except ValueError as exc:
        return CheckResult(f"model service {service_url}", False, str(exc))

    if port is None:
        if parsed.scheme == "https":
            port = 443
        elif parsed.scheme == "http":
            port = 80
        else:
            return CheckResult(f"model service {service_url}", False, "missing port for unknown scheme")

    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            return CheckResult(f"model service {service_url}", True, f"reachable within {timeout_seconds:.1f}s")
    except (OSError, ValueError) as exc:
        return CheckResult(f"model service {service_url}", False, str(exc))


def collect_prereq_results(
    *,
    required_packages: tuple[str, ...] | None = None,
    dataset_root: Path = DEFAULT_DATASET_ROOT,
    base_model_path: Path = DEFAULT_BASE_MODEL_PATH,
    stage1_adapter_path: Path = DEFAULT_STAGE1_ADAPTER_PATH,
    service_url: str | None = None,
    service_timeout_seconds: float = 1.0,
) -> list[CheckResult]:
    if required_packages is None:
        required_packages = REQUIRED_PACKAGES
    results = [_check_python_package(package_name) for package_name in required_packages]
    results.append(_check_directory("dataset mirror", dataset_root))
    results.append(_check_directory("base model", base_model_path))
    results.append(_check_directory("stage1 adapter", stage1_adapter_path))
    if base_model_path.is_dir() and _check_python_package("transformers").ok:
        results.append(_check_model_loading_compatibility(base_model_path))
    if service_url:
        results.append(_check_service_url(service_url, service_timeout_seconds))
    return results


def _render_summary(results: list[CheckResult]) -> str:
    failures = [result for result in results if not result.ok]
    status = "PASS" if not failures else "FAIL"
    lines = [f"Local training preflight: {status}"]
    lines.extend(
        f"[{'PASS' if result.ok else 'FAIL'}] {result.label} ({result.detail})"
        for result in results
    )
    if failures:
        lines.append(f"Missing prerequisites: {len(failures)}")
    else:
        lines.append("Missing prerequisites: 0")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Check local dataset, model, adapter, compatibility, and Python prerequisites "
            "before edge local training."
        )
    )
    parser.add_argument("--dataset-root", default=str(DEFAULT_DATASET_ROOT))
    parser.add_argument("--base-model-path", default=str(DEFAULT_BASE_MODEL_PATH))
    parser.add_argument("--stage1-adapter-path", default=str(DEFAULT_STAGE1_ADAPTER_PATH))
    parser.add_argument("--service-url")
    parser.add_argument("--service-timeout", type=float, default=1.0)
    return parser.parse_args()


def run_cli(args: argparse.Namespace) -> int:
    results = collect_prereq_results(
        dataset_root=Path(args.dataset_root),
        base_model_path=Path(args.base_model_path),
        stage1_adapter_path=Path(args.stage1_adapter_path),
        service_url=args.service_url,
        service_timeout_seconds=args.service_timeout,
    )
    print(_render_summary(results))
    return 0 if all(result.ok for result in results) else 1


def main() -> None:
    raise SystemExit(run_cli(parse_args()))


if __name__ == "__main__":
    main()
