from .config import Settings


def build_health_payload(settings: Settings) -> dict[str, object]:
    return {
        "status": "ok",
        "service": "central-edge-model-service",
        "model_name": settings.model_name,
        "adapters_enabled": settings.enable_adapters,
        "default_adapter": settings.default_adapter,
    }
