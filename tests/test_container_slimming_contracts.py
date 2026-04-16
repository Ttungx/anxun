from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCKERIGNORE = ROOT / ".dockerignore"
COMPOSE = ROOT / "docker-compose.yml"
EDGE_DOCKERFILE = ROOT / "edge-agent" / "Dockerfile"
CENTRAL_DOCKERFILE = ROOT / "central-agent" / "Dockerfile"
SVM_DOCKERFILE = ROOT / "svm-filter-service" / "Dockerfile"
SVM_REQUIREMENTS = ROOT / "svm-filter-service" / "requirements.txt"
LLM_DOCKERFILE = ROOT / "llm-service" / "Dockerfile"


def test_dockerignore_excludes_heavy_non_runtime_directories():
    text = DOCKERIGNORE.read_text(encoding="utf-8")

    assert "TrafficLLM-master" in text
    assert ".venv" in text
    assert ".git" in text
    assert "console/frontend/node_modules" in text
    assert "qwen3.5-0.8b" in text


def test_compose_uses_narrow_build_contexts_for_service_images():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "context: ./edge-agent" in text
    assert "context: ./central-agent" in text
    assert "context: ./svm-filter-service" in text
    assert "context: ./llm-service" in text


def test_service_dockerfiles_use_local_copy_paths():
    assert "COPY requirements.txt" in EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY requirements.txt" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY requirements.txt" in SVM_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in SVM_DOCKERFILE.read_text(encoding="utf-8")


def test_llm_service_dockerfile_uses_pinned_fetch_or_pinned_base_image():
    text = LLM_DOCKERFILE.read_text(encoding="utf-8")

    assert "git clone" not in text
    assert "cmake --build" not in text
    assert "COPY vendor/llama-server" not in text
    assert "LLAMA_SERVER_SHA256" in text
    assert "sha256sum -c" in text
    assert "libgomp1" in text
    assert 'cp -a "${LLAMA_DIR}" /opt/llama' in text
    assert 'ln -sf /opt/llama/llama-server /usr/local/bin/llama-server' in text


def test_llm_service_readme_no_longer_requires_manual_vendor_seed():
    text = (ROOT / "llm-service" / "README.md").read_text(encoding="utf-8")

    assert "vendor/llama-server 已就位" not in text
    assert "手动" not in text or "仅用于离线覆盖" in text
    assert "sha256" in text.lower()


def test_llm_service_lockfile_records_pinned_artifact():
    text = (ROOT / "llm-service" / "llama-server.lock").read_text(encoding="utf-8")

    assert "url=" in text
    assert "sha256=" in text


def test_llm_service_uses_current_keep_flag_in_runtime_docs_and_compose():
    compose_text = COMPOSE.read_text(encoding="utf-8")
    readme_text = (ROOT / "llm-service" / "README.md").read_text(encoding="utf-8")

    assert "--keep 0" in compose_text
    assert "--parallel 1" in compose_text
    assert "--cache-ram 0" in compose_text
    assert "--n-keep" not in compose_text
    assert "--memory-f32" not in compose_text
    assert "--keep 0" in readme_text
    assert "--parallel 1" in readme_text
    assert "--cache-ram 0" in readme_text
    assert "--n-keep" not in readme_text
    assert "--memory-f32" not in readme_text


def test_edge_agent_dockerfile_omits_unused_packet_cli_tools():
    text = EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "tshark" not in text
    assert "tcpdump" not in text


def test_svm_filter_service_requirements_cover_runtime_logger_dependency():
    text = SVM_REQUIREMENTS.read_text(encoding="utf-8")

    assert "loguru" in text


def test_edge_agent_main_uses_package_relative_imports():
    text = (ROOT / "edge-agent" / "app" / "main.py").read_text(encoding="utf-8")

    assert "from .central_reporter import CentralReporter" in text
    assert "from .evidence_cache import EvidenceCache" in text
    assert "from .flow_processor import FlowProcessor, Flow" in text
    assert "from .report_mapper import build_event_package" in text
    assert "from .traffic_tokenizer import TrafficTokenizer" in text
