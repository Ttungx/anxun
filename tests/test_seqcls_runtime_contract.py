from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_seqcls_service_is_profile_gated_and_not_causal_lm() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["central-edge-seqcls-service"]
    assert "seqcls" in service.get("profiles", [])
    env = service.get("environment") or []
    assert "SEQCLS_LOAD_WEIGHTS=false" in env
    assert "ENABLE_ADAPTERS=true" not in env
    dockerfile = (ROOT / "services/central-edge-seqcls-service/Dockerfile").read_text(encoding="utf-8")
    requirements = (ROOT / "services/central-edge-seqcls-service/requirements.txt").read_text(encoding="utf-8")
    assert "vllm" not in dockerfile.lower()
    assert "vllm" not in requirements
    start = (ROOT / "services/central-edge-seqcls-service/start.sh").read_text(encoding="utf-8")
    assert "vllm serve" not in start
    assert "8091" in start


def test_edge_agent_does_not_import_seqcls_heavy_deps() -> None:
    forbidden = ("import torch", "from torch", "import transformers", "from transformers", "import peft", "from peft")
    for path in (ROOT / "services/edge-agent/app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{path} imports {token}"


def test_edge_seqcls_shadow_defaults_off() -> None:
    main = (ROOT / "services/edge-agent/app/main.py").read_text(encoding="utf-8")
    shadow = (ROOT / "services/edge-agent/app/seqcls_shadow.py").read_text(encoding="utf-8")
    assert "ENABLE_SEQCLS_SHADOW" in main
    assert 'os.environ.get("ENABLE_SEQCLS_SHADOW", "false")' in shadow
    assert "decision_effect" in shadow
    assert "admission_eligible" in shadow
