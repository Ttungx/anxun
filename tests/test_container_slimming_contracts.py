from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCKERIGNORE = ROOT / ".dockerignore"
COMPOSE = ROOT / "docker-compose.yml"
EDGE_DOCKERFILE = ROOT / "services" / "edge-agent" / "Dockerfile"
CENTRAL_DOCKERFILE = ROOT / "services" / "central-agent" / "Dockerfile"
CENTRAL_EDGE_DOCKERFILE = ROOT / "services" / "central-edge-model-service" / "Dockerfile"
CENTRAL_EDGE_REQUIREMENTS = ROOT / "services" / "central-edge-model-service" / "requirements.txt"
SVM_DOCKERFILE = ROOT / "services" / "svm-filter-service" / "Dockerfile"
SVM_REQUIREMENTS = ROOT / "services" / "svm-filter-service" / "requirements.txt"


def _stripped_nonempty_lines(path: Path) -> set[str]:
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def _compose_service_block(service_name: str) -> list[str]:
    lines = COMPOSE.read_text(encoding="utf-8").splitlines()
    service_header = f"  {service_name}:"
    start = lines.index(service_header)
    block: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("  ") and not line.startswith("    "):
            break
        block.append(line)
    return block


def _compose_service_lines(service_name: str) -> set[str]:
    return {line.strip() for line in _compose_service_block(service_name) if line.strip()}


def _compose_service_environment(service_name: str) -> set[str]:
    block = _compose_service_block(service_name)
    env_values: set[str] = set()
    in_environment = False
    for line in block:
        stripped = line.strip()
        if stripped == "environment:":
            in_environment = True
            continue
        if not in_environment:
            continue
        if line.startswith("      - "):
            env_values.add(stripped.removeprefix("- ").strip())
            continue
        if stripped and not line.startswith("      "):
            break
    return env_values


def test_dockerignore_excludes_heavy_non_runtime_directories():
    lines = _stripped_nonempty_lines(DOCKERIGNORE)

    assert "TrafficLLM-master" in lines
    assert ".venv" in lines
    assert ".git" in lines
    assert "services/console/frontend/node_modules" in lines
    assert "training" in lines


def test_compose_uses_narrow_build_contexts_for_service_images():
    lines = _stripped_nonempty_lines(COMPOSE)

    assert "context: ./services/central-edge-model-service" in lines
    for service_name in ("edge-agent", "edge-agent-edge2", "edge-agent-edge3"):
        service_lines = _compose_service_lines(service_name)
        assert "context: ." in service_lines
        assert "dockerfile: services/edge-agent/Dockerfile" in service_lines
    assert "context: ./services/central-agent" in lines
    assert "context: ./services/svm-filter-service" in lines
    assert "context: ./llm-service" not in lines


def test_service_dockerfiles_use_local_copy_paths():
    assert "COPY requirements.txt" in CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")
    edge_text = EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY services/edge-agent/requirements.txt" in edge_text
    assert "COPY tanwei_traffic/ ./tanwei_traffic/" in edge_text
    assert "COPY services/edge-agent/app/ ./app/" in edge_text
    assert "COPY requirements.txt" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY requirements.txt" in SVM_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in SVM_DOCKERFILE.read_text(encoding="utf-8")


def test_python_service_dockerfiles_enable_pip_cache_mounts():
    dockerfiles = [
        CENTRAL_EDGE_DOCKERFILE,
        EDGE_DOCKERFILE,
        CENTRAL_DOCKERFILE,
        ROOT / "services" / "console" / "Dockerfile",
        SVM_DOCKERFILE,
    ]

    for dockerfile in dockerfiles:
        text = dockerfile.read_text(encoding="utf-8")

        assert "--mount=type=cache,target=/root/.cache/pip" in text
        assert "python -m pip install" in text


def test_console_frontend_dockerfile_uses_npm_cache_mount():
    text = (ROOT / "services" / "console" / "Dockerfile").read_text(encoding="utf-8")

    assert "--mount=type=cache,target=/root/.npm" in text
    assert "npm install --legacy-peer-deps" in text

def test_edge_agent_dockerfile_omits_unused_packet_cli_tools():
    text = EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "tshark" not in text
    assert "tcpdump" not in text


def test_shared_traffic_package_is_lightweight_and_included_without_training_assets():
    edge_text = EDGE_DOCKERFILE.read_text(encoding="utf-8")
    dockerignore_lines = _stripped_nonempty_lines(DOCKERIGNORE)
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "tanwei_traffic").glob("*.py")
    )

    assert "COPY tanwei_traffic/ ./tanwei_traffic/" in edge_text
    assert "training" in dockerignore_lines
    assert "COPY training" not in edge_text
    for forbidden in ("import torch", "import transformers", "import pandas", "import scapy"):
        assert forbidden not in source


def test_svm_filter_service_requirements_cover_runtime_logger_dependency():
    text = SVM_REQUIREMENTS.read_text(encoding="utf-8")

    assert "loguru" in text


def test_edge_agent_main_uses_package_relative_imports():
    text = (ROOT / "services" / "edge-agent" / "app" / "main.py").read_text(encoding="utf-8")

    assert "from .central_reporter import CentralReporter" in text
    assert "from .evidence_cache import EvidenceCache" in text
    assert "from .flow_processor import FlowProcessor, Flow" in text
    assert "from .report_mapper import build_event_package" in text
    assert "from .traffic_tokenizer import TrafficTokenizer" in text


def test_compose_uses_central_edge_model_service_for_edge_classification():
    compose_lines = _stripped_nonempty_lines(COMPOSE)
    central_edge_service_lines = _compose_service_lines("central-edge-model-service")
    central_edge_env = _compose_service_environment("central-edge-model-service")
    edge_agent_env = _compose_service_environment("edge-agent")

    assert "central-edge-model-service:" in compose_lines
    assert "LLM_SERVICE_URL=http://llm-service:8080" not in compose_lines
    assert "- ./training:/models:ro" in central_edge_service_lines
    assert "MODEL_PATH=/models/qwen3.5-0.8b" in central_edge_env
    assert "CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090" in edge_agent_env


def test_compose_keeps_adapter_slots_reserved_but_disabled_by_default():
    central_edge_env = _compose_service_environment("central-edge-model-service")

    assert "ENABLE_ADAPTERS=false" in central_edge_env
    assert "DEFAULT_ADAPTER=" in central_edge_env
    assert "CLASSIFICATION_ADAPTER_NAME=" in _compose_service_environment("edge-agent")
    assert "CLASSIFICATION_ADAPTER_NAME=" in _compose_service_environment("edge-agent-edge2")
    assert "CLASSIFICATION_ADAPTER_NAME=" in _compose_service_environment("edge-agent-edge3")


def test_multi_edge_profiles_keep_shared_model_service_contract():
    compose_lines = _stripped_nonempty_lines(COMPOSE)

    assert "edge-agent-edge2:" in compose_lines
    assert "edge-agent-edge3:" in compose_lines
    assert "CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090" in _compose_service_environment(
        "edge-agent"
    )
    assert "CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090" in _compose_service_environment(
        "edge-agent-edge2"
    )
    assert "CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090" in _compose_service_environment(
        "edge-agent-edge3"
    )


def test_central_edge_model_service_dockerfile_exists_and_uses_local_model_mount():
    text = CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "vllm" in text.lower()
    assert "/models/qwen3.5-0.8b" in text
    assert "start.sh" in text


def test_central_edge_model_service_dockerfile_uses_upgraded_python_and_tsinghua_mirror():
    text = CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "FROM python:3.12-slim" in text
    assert "PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple/" in text
    assert "PIP_TRUSTED_HOST=pypi.tuna.tsinghua.edu.cn" in text


def test_central_edge_model_service_dockerfile_installs_c_compiler_for_triton():
    text = CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "apt-get install -y --no-install-recommends" in text
    assert "gcc" in text
    assert "g++" in text
    assert "ENV CC=gcc" in text


def test_central_edge_model_service_requirements_pin_upgraded_runtime_stack():
    text = CENTRAL_EDGE_REQUIREMENTS.read_text(encoding="utf-8")

    assert "fastapi==0.136.0" in text
    assert "uvicorn[standard]==0.44.0" in text
    assert "pydantic==2.13.2" in text
    assert "pydantic-settings==2.13.1" in text
    assert "httpx==0.28.1" in text
    assert "vllm==0.19.0" in text


def test_central_edge_model_service_healthcheck_waits_for_real_upstream_readiness():
    service_lines = _compose_service_lines("central-edge-model-service")

    assert any("python" in line and "upstream_ready" in line for line in service_lines)
    assert "start_period: 180s" in service_lines


def test_central_edge_model_service_reserves_nvidia_gpu_for_vllm():
    service_lines = _compose_service_lines("central-edge-model-service")
    central_edge_env = _compose_service_environment("central-edge-model-service")

    assert "devices:" in service_lines
    assert "- driver: nvidia" in service_lines
    assert "count: 1" in service_lines
    assert "capabilities: [gpu]" in service_lines
    assert "VLLM_GPU_MEMORY_UTILIZATION=0.8" in central_edge_env


def test_central_edge_model_service_start_script_supervises_both_processes():
    text = (ROOT / "services" / "central-edge-model-service" / "start.sh").read_text(encoding="utf-8")

    assert 'UVICORN_PID=$!' in text
    assert 'kill "${UVICORN_PID}"' in text
    assert 'exec uvicorn' not in text


def test_central_agent_keeps_external_llm_configuration():
    central_agent_lines = _compose_service_lines("central-agent")
    central_agent_env = _compose_service_environment("central-agent")
    llm_client_text = (ROOT / "services" / "central-agent" / "app" / "llm_client.py").read_text(encoding="utf-8")

    assert "EXTERNAL_LLM_BASE_URL=${EXTERNAL_LLM_BASE_URL:-}" in central_agent_env
    assert "EXTERNAL_LLM_API_KEY=${EXTERNAL_LLM_API_KEY:-}" in central_agent_env
    assert "EXTERNAL_LLM_MODEL=${EXTERNAL_LLM_MODEL:-gpt-4o-mini}" in central_agent_env
    assert 'os.getenv("EXTERNAL_LLM_BASE_URL"' in llm_client_text
    assert 'os.getenv("EXTERNAL_LLM_API_KEY"' in llm_client_text
    assert all(not env_line.startswith("CLASSIFICATION_") for env_line in central_agent_env)
    assert all("central-edge-model-service" not in line for line in central_agent_lines)
    assert "CLASSIFICATION_" not in llm_client_text
    assert "central-edge-model-service" not in llm_client_text
