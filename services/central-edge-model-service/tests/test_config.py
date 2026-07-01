import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.config import Settings


def _bash_path(path: Path) -> str:
    raw_path = str(path)
    if os.name == "nt":
        drive = path.drive.rstrip(":").lower()
        if drive:
            return "/mnt/" + drive + "/" + "/".join(path.parts[1:])
    return raw_path


def _run_start_script(*, bin_dir: Path, env_overrides: dict[str, str]) -> None:
    exports = [
        f"export PATH={shlex.quote(_bash_path(bin_dir))}:\"$PATH\"",
        *(f"export {key}={shlex.quote(value)}" for key, value in env_overrides.items()),
        f"cd {shlex.quote(_bash_path(SERVICE_DIR))}",
        "exec ./start.sh",
    ]
    subprocess.run(["bash", "-lc", "; ".join(exports)], check=True, cwd=SERVICE_DIR)


def test_settings_disable_adapters_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_ADAPTERS", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER_PATH", raising=False)
    monkeypatch.delenv("VLLM_MAX_LORA_RANK", raising=False)
    monkeypatch.delenv("MODEL_PATH", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)

    settings = Settings()

    assert settings.enable_adapters is False
    assert settings.default_adapter == ""
    assert settings.default_adapter_path == ""
    assert settings.vllm_max_lora_rank == 32
    assert settings.model_path == "/models/qwen3.5-0.8b"
    assert settings.model_name == "qwen3.5-0.8b"


def test_settings_proxy_runtime_defaults_contract_exact(monkeypatch):
    monkeypatch.delenv("UPSTREAM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("UPSTREAM_TRUST_ENV", raising=False)
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("VLLM_GPU_MEMORY_UTILIZATION", raising=False)
    monkeypatch.delenv("ENABLE_ADAPTERS", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER_PATH", raising=False)
    monkeypatch.delenv("VLLM_MAX_LORA_RANK", raising=False)
    monkeypatch.delenv("MODEL_PATH", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)

    settings = Settings()

    assert settings.vllm_base_url == "http://127.0.0.1:8000"
    assert settings.upstream_timeout_seconds == 60.0
    assert settings.upstream_trust_env is False
    assert settings.vllm_gpu_memory_utilization == 0.8
    assert settings.vllm_max_lora_rank == 32
    assert settings.model_path == "/models/qwen3.5-0.8b"
    assert settings.model_name == "qwen3.5-0.8b"
    assert settings.enable_adapters is False
    assert settings.default_adapter == ""
    assert settings.default_adapter_path == ""


def test_settings_support_default_adapter_path(monkeypatch):
    monkeypatch.setenv("ENABLE_ADAPTERS", "true")
    monkeypatch.setenv("DEFAULT_ADAPTER", "edge-traffic-v1")
    monkeypatch.setenv("DEFAULT_ADAPTER_PATH", "/models/adapter/edge-traffic-v1")
    monkeypatch.setenv("VLLM_MAX_LORA_RANK", "32")

    settings = Settings()

    assert settings.enable_adapters is True
    assert settings.default_adapter == "edge-traffic-v1"
    assert settings.default_adapter_path == "/models/adapter/edge-traffic-v1"
    assert settings.vllm_max_lora_rank == 32


def test_settings_support_local_smoke_runtime_overrides(monkeypatch):
    monkeypatch.setenv("UPSTREAM_TRUST_ENV", "true")

    settings = Settings()

    assert settings.upstream_trust_env is True


def test_start_script_emits_opt_in_local_smoke_runtime_flags(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    vllm_args_path = tmp_path / "vllm-args.txt"
    uvicorn_args_path = tmp_path / "uvicorn-args.txt"

    for script_name, output_path in (
        ("vllm", vllm_args_path),
        ("uvicorn", uvicorn_args_path),
    ):
        script_path = bin_dir / script_name
        script_path.write_text(
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$@\" > {_bash_path(output_path)}\n",
            encoding="utf-8",
            newline="\n",
        )
        script_path.chmod(script_path.stat().st_mode | stat.S_IEXEC)

    _run_start_script(
        bin_dir=bin_dir,
        env_overrides={
            "VLLM_MAX_MODEL_LEN": "1024",
            "VLLM_ENFORCE_EAGER": "True",
        },
    )

    vllm_args = vllm_args_path.read_text(encoding="utf-8").splitlines()
    uvicorn_args = uvicorn_args_path.read_text(encoding="utf-8").splitlines()

    assert "--max-model-len" in vllm_args
    assert "1024" in vllm_args
    assert "--enforce-eager" in vllm_args
    assert uvicorn_args[:3] == ["app.main:app", "--host", "0.0.0.0"]


def test_start_script_emits_adapter_flags_when_enabled(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    vllm_args_path = tmp_path / "vllm-args.txt"
    uvicorn_args_path = tmp_path / "uvicorn-args.txt"

    for script_name, output_path in (
        ("vllm", vllm_args_path),
        ("uvicorn", uvicorn_args_path),
    ):
        script_path = bin_dir / script_name
        script_path.write_text(
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$@\" > {_bash_path(output_path)}\n",
            encoding="utf-8",
            newline="\n",
        )
        script_path.chmod(script_path.stat().st_mode | stat.S_IEXEC)

    _run_start_script(
        bin_dir=bin_dir,
        env_overrides={
            "ENABLE_ADAPTERS": "true",
            "DEFAULT_ADAPTER": "qwen3.5-0.8b-competition",
            "DEFAULT_ADAPTER_PATH": "/models/adapter/qwen3.5-0.8b-competition",
            "VLLM_MAX_LORA_RANK": "16",
        },
    )

    vllm_args = vllm_args_path.read_text(encoding="utf-8").splitlines()
    assert "--enable-lora" in vllm_args
    assert "--max-lora-rank" in vllm_args
    assert "16" in vllm_args
    assert "--lora-modules" in vllm_args
    assert "qwen3.5-0.8b-competition=/models/adapter/qwen3.5-0.8b-competition" in vllm_args
    assert uvicorn_args_path.read_text(encoding="utf-8").splitlines()[:3] == [
        "app.main:app",
        "--host",
        "0.0.0.0",
    ]
