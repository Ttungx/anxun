from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_path: str = Field(default="/models/qwen3.5-0.8b", alias="MODEL_PATH")
    model_name: str = Field(default="qwen3.5-0.8b", alias="MODEL_NAME")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8090, alias="PORT")
    api_key: str = Field(default="", alias="API_KEY")
    vllm_base_url: str = Field(default="http://127.0.0.1:8000", alias="VLLM_BASE_URL")
    vllm_gpu_memory_utilization: float = Field(default=0.8, alias="VLLM_GPU_MEMORY_UTILIZATION")
    upstream_timeout_seconds: float = Field(default=60.0, alias="UPSTREAM_TIMEOUT_SECONDS")
    upstream_trust_env: bool = Field(default=False, alias="UPSTREAM_TRUST_ENV")
    enable_adapters: bool = Field(default=False, alias="ENABLE_ADAPTERS")
    default_adapter: str = Field(default="", alias="DEFAULT_ADAPTER")
    default_adapter_path: str = Field(default="", alias="DEFAULT_ADAPTER_PATH")
    vllm_max_lora_rank: int = Field(default=32, alias="VLLM_MAX_LORA_RANK")

    model_config = SettingsConfigDict(populate_by_name=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
