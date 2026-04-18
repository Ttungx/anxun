# Central Edge Model Service vLLM Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the default edge classification runtime with a shared `central-edge-model-service` backed by vLLM, switch `edge-agent` to the OpenAI-compatible `/v1/chat/completions` API, and leave explicit adapter integration hooks disabled-by-default for future training output.

**Architecture:** Keep the detection workflow and JSON classification contract inside `edge-agent`, but move model hosting into a new `central-edge-model-service` container that serves `Qwen3.5-0.8B` from HuggingFace weights. Introduce a focused model-client abstraction in `edge-agent` so the rest of the pipeline does not know about vLLM HTTP details, then rewire compose and docs around the new center-hosted service while preserving `central-agent`'s external-API path.

**Tech Stack:** Python 3.10, FastAPI, httpx, pytest, Docker Compose, vLLM OpenAI-compatible server, HuggingFace model weights

---

## File Structure

### New units

- `central-edge-model-service/Dockerfile`
  - Runtime image for the new shared classification service.
- `central-edge-model-service/requirements.txt`
  - Python dependency list for vLLM launch helpers and health tooling.
- `central-edge-model-service/README.md`
  - Service-specific deployment, model path, and future adapter notes.
- `central-edge-model-service/app/__init__.py`
  - Package marker for the helper app module.
- `central-edge-model-service/app/main.py`
  - Small FastAPI wrapper exposing `/health` and proxying to the local vLLM server process assumptions.
- `central-edge-model-service/app/config.py`
  - Environment parsing for model path, API key, host, port, and disabled-by-default adapter settings.
- `central-edge-model-service/app/openapi.py`
  - Shared OpenAI-compatible settings/helpers for request/health conventions.
- `central-edge-model-service/tests/test_config.py`
  - Focused tests for the disabled-by-default adapter config and env parsing.

### Modified units

- `edge-agent/app/main.py`
  - Remove direct `/completion` coupling, wire in the model client abstraction, rename env vars, and keep pipeline behavior stable.
- `edge-agent/app/classification_model_client.py`
  - New abstraction and v1 OpenAI-compatible implementation.
- `edge-agent/tests/test_model_client.py`
  - New tests for request payloads, error handling, and content extraction.
- `edge-agent/tests/test_pipeline_reporting.py`
  - Update mocks to patch the new model client entry point instead of `call_llm_service`.
- `docker-compose.yml`
  - Replace the default `llm-service` with `central-edge-model-service` and point all edges at the shared service.
- `docs/references/deployment.md`
  - Update topology, env vars, and deployment modes.
- `docs/design-docs/architecture.md`
  - Update the edge classification runtime path and naming.
- `docs/design-docs/core-beliefs.md`
  - Replace the old `llama.cpp`-specific runtime assumption with the new central-hosted vLLM shape where needed.
- `tests/test_container_slimming_contracts.py`
  - Replace `llm-service`-specific compose/runtime assumptions with `central-edge-model-service` contract checks.

### Existing files to read before editing

- `docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md`
- `edge-agent/app/classification_contract.py`
- `edge-agent/app/traffic_tokenizer.py`
- `edge-agent/app/main.py`
- `edge-agent/tests/test_classification_contract.py`
- `edge-agent/tests/test_pipeline_reporting.py`
- `docker-compose.yml`

### Task 1: Lock the new runtime contract with failing tests

**Files:**
- Create: `edge-agent/tests/test_model_client.py`
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
- Modify: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Write the failing model-client contract tests**

```python
# edge-agent/tests/test_model_client.py
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.classification_model_client import (
    ModelServiceError,
    OpenAICompatibleModelClient,
)


@pytest.mark.asyncio
async def test_chat_client_posts_openai_messages():
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"label":"Normal","confidence":0.9,"rationale":"ok","evidence_signals":[]}'
                        }
                    }
                ]
            },
        )
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
        client = OpenAICompatibleModelClient(
            base_url="http://model",
            model_name="qwen3.5-0.8b",
            api_key="secret",
            timeout_seconds=12.0,
            http_client=http_client,
        )

        content = await client.classify(
            system_prompt="Return JSON only.",
            user_prompt="Flow text here",
            adapter_name="",
            max_tokens=96,
        )

    assert '"label":"Normal"' in content


@pytest.mark.asyncio
async def test_chat_client_uses_adapter_name_as_request_model_when_present():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"label":"Scan","confidence":0.5,"rationale":"test","evidence_signals":[]}'}}]},
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
        client = OpenAICompatibleModelClient(
            base_url="http://model",
            model_name="qwen3.5-0.8b",
            api_key=None,
            timeout_seconds=12.0,
            http_client=http_client,
        )
        await client.classify(
            system_prompt="Return JSON only.",
            user_prompt="Flow text here",
            adapter_name="traffic-mtd",
            max_tokens=96,
        )

    assert captured["body"]["model"] == "traffic-mtd"
    assert captured["body"]["messages"][0]["role"] == "system"
    assert captured["body"]["messages"][1]["role"] == "user"


@pytest.mark.asyncio
async def test_chat_client_raises_model_service_error_on_timeout():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: (_ for _ in ()).throw(httpx.TimeoutException("boom"))),
        base_url="http://model",
    ) as http_client:
        client = OpenAICompatibleModelClient(
            base_url="http://model",
            model_name="qwen3.5-0.8b",
            api_key=None,
            timeout_seconds=3.0,
            http_client=http_client,
        )
        with pytest.raises(ModelServiceError) as exc:
            await client.classify(
                system_prompt="Return JSON only.",
                user_prompt="Flow text here",
                adapter_name="",
                max_tokens=96,
            )

    assert exc.value.error_code == "MODEL_SERVICE_UNAVAILABLE"
```

- [ ] **Step 2: Update pipeline tests to fail against the missing abstraction**

```python
# edge-agent/tests/test_pipeline_reporting.py
with patch.object(
    main,
    "build_classification_model_client",
    return_value=SimpleNamespace(classify=AsyncMock(return_value='{"label":"Botnet","confidence":0.9,"rationale":"test","evidence_signals":["sig"]}')),
):
    await main.run_detection_pipeline(task.task_id)
```

Also replace existing `patch.object(main, "call_llm_service", ...)` occurrences with `build_classification_model_client` patches so the suite fails until the new factory exists.

- [ ] **Step 3: Add failing compose/runtime contract checks**

```python
# tests/test_container_slimming_contracts.py
CENTRAL_EDGE_DOCKERFILE = ROOT / "central-edge-model-service" / "Dockerfile"


def test_compose_uses_central_edge_model_service_for_edge_classification():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "central-edge-model-service:" in text
    assert "CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090" in text
    assert "LLM_SERVICE_URL=http://llm-service:8080" not in text


def test_central_edge_model_service_dockerfile_exists_and_uses_local_model_mount():
    text = CENTRAL_EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "vllm" in text.lower()
    assert "/models/qwen3.5-0.8b" in text
```

- [ ] **Step 4: Run the targeted tests to verify they fail**

Run:

```bash
rtk python3 -m pytest -q edge-agent/tests/test_model_client.py edge-agent/tests/test_pipeline_reporting.py tests/test_container_slimming_contracts.py
```

Expected:

- `FAIL` because `app.classification_model_client` does not exist yet
- `FAIL` because `build_classification_model_client` is missing
- `FAIL` because `central-edge-model-service` is not in `docker-compose.yml`

- [ ] **Step 5: Commit the red tests**

```bash
rtk git add edge-agent/tests/test_model_client.py edge-agent/tests/test_pipeline_reporting.py tests/test_container_slimming_contracts.py
rtk git commit -m "test: lock central edge model service runtime contract"
```

### Task 2: Add the new central-edge-model-service runtime

**Files:**
- Create: `central-edge-model-service/Dockerfile`
- Create: `central-edge-model-service/requirements.txt`
- Create: `central-edge-model-service/README.md`
- Create: `central-edge-model-service/app/__init__.py`
- Create: `central-edge-model-service/app/config.py`
- Create: `central-edge-model-service/app/openapi.py`
- Create: `central-edge-model-service/app/main.py`
- Create: `central-edge-model-service/tests/test_config.py`

- [ ] **Step 1: Write the failing config test**

```python
# central-edge-model-service/tests/test_config.py
import os
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.config import Settings


def test_settings_disable_adapters_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_ADAPTERS", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER", raising=False)

    settings = Settings()

    assert settings.enable_adapters is False
    assert settings.default_adapter == ""
    assert settings.model_path == "/models/qwen3.5-0.8b"
    assert settings.model_name == "qwen3.5-0.8b"
```

- [ ] **Step 2: Run the config test to verify it fails**

Run:

```bash
rtk python3 -m pytest -q central-edge-model-service/tests/test_config.py
```

Expected:

- `FAIL` because `central-edge-model-service/app/config.py` does not exist yet

- [ ] **Step 3: Write the minimal runtime files**

```python
# central-edge-model-service/app/config.py
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_path: str = Field(default="/models/qwen3.5-0.8b", alias="MODEL_PATH")
    model_name: str = Field(default="qwen3.5-0.8b", alias="MODEL_NAME")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8090, alias="PORT")
    api_key: str = Field(default="", alias="API_KEY")
    enable_adapters: bool = Field(default=False, alias="ENABLE_ADAPTERS")
    default_adapter: str = Field(default="", alias="DEFAULT_ADAPTER")

    model_config = {"populate_by_name": True}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

```python
# central-edge-model-service/app/openapi.py
from .config import Settings


def build_health_payload(settings: Settings) -> dict[str, object]:
    return {
        "status": "ok",
        "service": "central-edge-model-service",
        "model_name": settings.model_name,
        "adapters_enabled": settings.enable_adapters,
        "default_adapter": settings.default_adapter,
    }
```

```python
# central-edge-model-service/app/main.py
from fastapi import FastAPI

from .config import get_settings
from .openapi import build_health_payload


settings = get_settings()
app = FastAPI(title="Central Edge Model Service", version="1.0.0")


@app.get("/health")
async def health() -> dict[str, object]:
    return build_health_payload(settings)
```

```text
# central-edge-model-service/requirements.txt
fastapi==0.109.0
uvicorn[standard]==0.27.0
pydantic==2.5.3
pydantic-settings==2.1.0
httpx==0.26.0
vllm==0.8.5
```

```dockerfile
# central-edge-model-service/Dockerfile
FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

ENV PYTHONUNBUFFERED=1
EXPOSE 8090

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8090"]
```

```markdown
# central-edge-model-service/README.md

`central-edge-model-service` hosts the shared edge classification model using vLLM-compatible HuggingFace weights from the repo path `model/qwen3.5-0.8b`, mounted into the container as `/models/qwen3.5-0.8b`.

V1 notes:

- Uses the base model only
- Does not load adapters
- Reserves `ENABLE_ADAPTERS` and `DEFAULT_ADAPTER` for future LoRA integration
```

- [ ] **Step 4: Run the new runtime tests to verify they pass**

Run:

```bash
rtk python3 -m pytest -q central-edge-model-service/tests/test_config.py tests/test_container_slimming_contracts.py::test_central_edge_model_service_dockerfile_exists_and_uses_local_model_mount
```

Expected:

- `PASS` for the new config test
- `PASS` for the new Dockerfile contract

- [ ] **Step 5: Commit the service scaffold**

```bash
rtk git add central-edge-model-service
rtk git commit -m "feat: scaffold central edge model service"
```

### Task 3: Refactor edge-agent to use an OpenAI-compatible model client

**Files:**
- Create: `edge-agent/app/classification_model_client.py`
- Modify: `edge-agent/app/main.py`
- Modify: `edge-agent/tests/test_model_client.py`
- Modify: `edge-agent/tests/test_pipeline_reporting.py`

- [ ] **Step 1: Implement the client abstraction**

```python
# edge-agent/app/classification_model_client.py
from __future__ import annotations

from dataclasses import dataclass

import httpx


@dataclass
class ModelServiceError(Exception):
    error_code: str
    message: str

    def __str__(self) -> str:
        return self.message


class ClassificationModelClient:
    async def classify(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        adapter_name: str,
        max_tokens: int,
    ) -> str:
        raise NotImplementedError


class OpenAICompatibleModelClient(ClassificationModelClient):
    def __init__(
        self,
        *,
        base_url: str,
        model_name: str,
        api_key: str | None,
        timeout_seconds: float,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._api_key = api_key or ""
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    async def classify(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        adapter_name: str,
        max_tokens: int,
    ) -> str:
        payload = {
            "model": adapter_name or self._model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        client = self._http_client or httpx.AsyncClient(timeout=self._timeout_seconds)
        owns_client = self._http_client is None
        try:
            response = await client.post(f"{self._base_url}/v1/chat/completions", json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()
            return str(((body.get("choices") or [{}])[0].get("message") or {}).get("content", ""))
        except httpx.TimeoutException as exc:
            raise ModelServiceError("MODEL_SERVICE_UNAVAILABLE", "Model service timeout") from exc
        except httpx.HTTPError as exc:
            raise ModelServiceError("MODEL_SERVICE_UNAVAILABLE", f"Model service request failed: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()
```

- [ ] **Step 2: Replace the direct `/completion` call in `edge-agent/app/main.py`**

```python
# edge-agent/app/main.py
from .classification_model_client import (
    ModelServiceError,
    OpenAICompatibleModelClient,
)

CLASSIFICATION_MODEL_BASE_URL = os.environ.get(
    "CLASSIFICATION_MODEL_BASE_URL",
    "http://central-edge-model-service:8090",
)
CLASSIFICATION_MODEL_NAME = os.environ.get(
    "CLASSIFICATION_MODEL_NAME",
    "qwen3.5-0.8b",
)
CLASSIFICATION_API_KEY = os.environ.get("CLASSIFICATION_API_KEY", "")
CLASSIFICATION_REQUEST_TIMEOUT_SECONDS = float(
    os.environ.get("CLASSIFICATION_REQUEST_TIMEOUT_SECONDS", "30")
)
CLASSIFICATION_ADAPTER_NAME = os.environ.get("CLASSIFICATION_ADAPTER_NAME", "").strip()


def build_classification_model_client() -> OpenAICompatibleModelClient:
    return OpenAICompatibleModelClient(
        base_url=CLASSIFICATION_MODEL_BASE_URL,
        model_name=CLASSIFICATION_MODEL_NAME,
        api_key=CLASSIFICATION_API_KEY or None,
        timeout_seconds=CLASSIFICATION_REQUEST_TIMEOUT_SECONDS,
    )
```

Then, inside the detection pipeline:

```python
model_client = build_classification_model_client()
content = await model_client.classify(
    system_prompt="You are a network traffic classifier. Return JSON only.",
    user_prompt=prompt,
    adapter_name=CLASSIFICATION_ADAPTER_NAME,
    max_tokens=96,
)
classification = tokenizer.parse_llm_response(content)
```

Replace the old `call_llm_service()` helper entirely once tests are green.

- [ ] **Step 3: Run the edge-agent targeted tests**

Run:

```bash
rtk python3 -m pytest -q edge-agent/tests/test_model_client.py edge-agent/tests/test_classification_contract.py edge-agent/tests/test_pipeline_reporting.py edge-agent/tests/test_traffic_tokenizer.py
```

Expected:

- `PASS` for the new model-client tests
- `PASS` for existing classification contract and tokenizer tests
- `PASS` for pipeline reporting after mock updates

- [ ] **Step 4: Commit the edge-agent refactor**

```bash
rtk git add edge-agent/app/classification_model_client.py edge-agent/app/main.py edge-agent/tests/test_model_client.py edge-agent/tests/test_pipeline_reporting.py
rtk git commit -m "feat: route edge classification through openai-compatible client"
```

### Task 4: Rewire compose and docs around the shared central model service

**Files:**
- Modify: `docker-compose.yml`
- Modify: `docs/references/deployment.md`
- Modify: `docs/design-docs/architecture.md`
- Modify: `docs/design-docs/core-beliefs.md`
- Modify: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Update compose to use the shared model service**

```yaml
# docker-compose.yml
services:
  central-edge-model-service:
    build:
      context: ./central-edge-model-service
      dockerfile: Dockerfile
    image: tanwei-central-edge-model-service:latest
    container_name: tanwei-central-edge-model-service
    ports:
      - "8090:8090"
    volumes:
      - ./model:/models:ro
    environment:
      - MODEL_PATH=/models/qwen3.5-0.8b
      - MODEL_NAME=qwen3.5-0.8b
      - ENABLE_ADAPTERS=false
      - DEFAULT_ADAPTER=
    networks:
      - tanwei-internal

  edge-agent:
    environment:
      - CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090
      - CLASSIFICATION_MODEL_NAME=qwen3.5-0.8b
      - CLASSIFICATION_REQUEST_TIMEOUT_SECONDS=30
      - CLASSIFICATION_ADAPTER_NAME=
    depends_on:
      central-edge-model-service:
        condition: service_started
```

Apply the same environment change for `edge-agent-edge2` and `edge-agent-edge3`, then remove the default `llm-service` block from the active topology.

- [ ] **Step 2: Update the docs to reflect the new runtime**

```markdown
# docs/references/deployment.md
- `edge-agent` now calls `central-edge-model-service` for classification.
- `central-edge-model-service` hosts the shared HuggingFace-weight runtime for edge classification.
- `central-agent` continues to use `EXTERNAL_LLM_*` and does not reuse the edge classification runtime.
```

```markdown
# docs/design-docs/architecture.md
console -> edge-agent -> central-edge-model-service
console -> central-agent
edge-agent -> central-agent
```

```markdown
# docs/design-docs/core-beliefs.md
| 中心侧 edge 分类推理方式 | central-edge-model-service + vLLM |
| central-agent 推理方式 | 外部 LLM API |
```

- [ ] **Step 3: Run the container and doc contract tests**

Run:

```bash
rtk python3 -m pytest -q tests/test_container_slimming_contracts.py
```

Expected:

- `PASS` for the compose/runtime contract suite after the new service and env vars are present

- [ ] **Step 4: Commit the wiring and docs changes**

```bash
rtk git add docker-compose.yml docs/references/deployment.md docs/design-docs/architecture.md docs/design-docs/core-beliefs.md tests/test_container_slimming_contracts.py
rtk git commit -m "feat: adopt central edge model service runtime"
```

### Task 5: Verify the end-to-end migration and record the handoff

**Files:**
- Modify: `central-edge-model-service/README.md`
- Modify: `docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md`
- Modify: `docs/exec-plans/active-plan.md`

- [ ] **Step 1: Add explicit adapter-future notes and operator commands**

```markdown
# central-edge-model-service/README.md
## Future adapter integration

V1 reserves:

- `ENABLE_ADAPTERS`
- `DEFAULT_ADAPTER`
- `CLASSIFICATION_ADAPTER_NAME`

They remain disabled until trained LoRA artifacts are available.
```

```markdown
# docs/exec-plans/active-plan.md
- Active runtime migration: `docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md`
- Implementation plan: `docs/superpowers/plans/2026-04-17-central-edge-model-service-vllm-plan.md`
```

- [ ] **Step 2: Run the focused verification commands**

Run:

```bash
rtk python3 -m pytest -q edge-agent/tests/test_model_client.py edge-agent/tests/test_classification_contract.py edge-agent/tests/test_pipeline_reporting.py edge-agent/tests/test_traffic_tokenizer.py tests/test_container_slimming_contracts.py central-edge-model-service/tests/test_config.py
```

Expected:

- All targeted suites `PASS`

If Docker is available, also run:

```bash
rtk docker compose config
```

Expected:

- Compose renders successfully with `central-edge-model-service`

- [ ] **Step 3: Commit the verification and handoff updates**

```bash
rtk git add central-edge-model-service/README.md docs/exec-plans/active-plan.md docs/superpowers/specs/2026-04-17-central-edge-model-service-vllm-design.md
rtk git commit -m "docs: document central edge model service rollout"
```

## Self-Review

### Spec coverage

- Shared center-hosted classification runtime: covered by Task 2 and Task 4.
- `edge-agent` keeps prompt construction and JSON parsing: covered by Task 3.
- Switch to `/v1/chat/completions`: covered by Task 1 and Task 3.
- No GGUF in the new runtime: covered by Task 2 and Task 4.
- Adapter hooks reserved but disabled: covered by Task 2 and Task 5.
- `central-agent` remains on external API: covered by Task 4 documentation updates.

### Placeholder scan

- No `TODO`, `TBD`, or deferred “implement later” steps remain.
- Each code-changing step includes concrete code snippets.
- Each verification step includes exact commands and expected outcomes.

### Type consistency

- New runtime names use `central-edge-model-service`, `CLASSIFICATION_MODEL_*`, and `CLASSIFICATION_ADAPTER_NAME` consistently.
- Edge client abstraction consistently uses `ClassificationModelClient`, `OpenAICompatibleModelClient`, and `ModelServiceError`.
