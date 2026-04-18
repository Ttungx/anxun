from .config import Settings


def build_health_payload(settings: Settings, upstream_ready: bool) -> dict[str, object]:
    return {
        "status": "ok" if upstream_ready else "starting",
        "service": "central-edge-model-service",
        "model_name": settings.model_name,
        "upstream_ready": upstream_ready,
        "adapters_enabled": settings.enable_adapters,
        "default_adapter": settings.default_adapter,
    }
