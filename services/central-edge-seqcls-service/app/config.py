from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

EXPECTED_PACKAGE_ID = "minicpm5-1b-ustc-seqcls-v1"
EXPECTED_TASK_ID = "encrypted-malware-traffic/v1"
EXPECTED_VIEW_VERSION = "tanwei.llm-render/v1"
EXPECTED_OBSERVATION_SCHEMA = "tanwei.flow-observation/v2"
REQUEST_SCHEMA = "tanwei-seqcls-request/v1"
PREDICTION_SCHEMA = "tanwei-seqcls-prediction/v1"
SIGNAL_MAPPING_VERSION = "tanwei-seqcls-signal/v1"


class Settings(BaseSettings):
    package_dir: str = Field(default="", alias="SEQCLS_PACKAGE_DIR")
    base_model_path: str = Field(default="", alias="SEQCLS_BASE_MODEL_PATH")
    expected_package_id: str = Field(default=EXPECTED_PACKAGE_ID, alias="SEQCLS_EXPECTED_PACKAGE_ID")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8091, alias="PORT")
    api_key: str = Field(default="", alias="API_KEY")
    load_weights: bool = Field(default=False, alias="SEQCLS_LOAD_WEIGHTS")
    max_batch: int = Field(default=8, alias="SEQCLS_MAX_BATCH")
    max_packets: int = Field(default=10, alias="SEQCLS_MAX_PACKETS")
    device: str = Field(default="auto", alias="SEQCLS_DEVICE")

    model_config = SettingsConfigDict(populate_by_name=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
