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
    assert settings.vllm_gpu_memory_utilization == 0.8
    assert settings.model_path == "/models/qwen3.5-0.8b"
    assert settings.model_name == "qwen3.5-0.8b"
    assert settings.enable_adapters is False
    assert settings.default_adapter == ""
    assert settings.default_adapter_path == ""
    assert settings.vllm_max_lora_rank == 32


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
