# Dependency Slimming Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduce build-time and runtime dependency weight across the repo by shrinking Docker build context, removing unnecessary runtime packages, and replacing `llm-service` source compilation with a pinned prebuilt runtime path.

**Architecture:** Prioritize slimming the container/build chain first because current startup cost is dominated by oversized Docker contexts and `llm-service` source compilation. Keep application behavior unchanged: the plan focuses on packaging, build mechanics, and dependency consolidation. Treat `TrafficLLM-master` and local model/data directories as reference/runtime inputs, not as part of normal image build context.

**Tech Stack:** Docker Compose, Dockerfiles, Python requirements, FastAPI services, React/Vite console, pytest/unittest-based contract checks

---

## Research Findings

### Measured repository hotspots

- `TrafficLLM-master`: `3290.8 MB`
- `qwen3.5-0.8b`: `507.8 MB`
- `.venv`: `440.6 MB`
- `console/frontend/node_modules`: `169.8 MB`
- `data/test_traffic`: `40.8 MB`
- `.git`: `27.2 MB`

The largest git-ignored directories are still part of the current Docker build context when service builds use repo-root context. This is why earlier `docker compose up --build` streamed hundreds of MB before the build even reached application code.

### llm-service experiment summary

- Current `llm-service/Dockerfile` still clones `llama.cpp` and compiles `llama-server` during image build.
- In this environment, source-build failed because:
  - `git clone https://github.com/ggerganov/llama.cpp.git` hit CA / certificate verification failure.
  - build time and external network dependency are both too high for normal local startup.
- `docker manifest inspect ghcr.io/ggerganov/llama.cpp:server` returned `manifest unknown`, which is a strong sign that the old namespace/tag is no longer the right target.
- `docker manifest inspect ghcr.io/ggml-org/llama.cpp:server` reached the registry but failed with `EOF`, which means “use a remote prebuilt image” is plausible, but this environment is still network-flaky enough that the implementation should prefer a pre-staged binary artifact or an internal mirrored image instead of compile-from-source.

### edge-agent runtime package experiment summary

- Code search found no runtime usage of `tshark`, `tcpdump`, `dumpcap`, `wireshark`, or Python subprocess wrappers around those tools.
- `edge-agent/app/flow_processor.py` reads pcap directly through `scapy.all.PcapReader`, so the current pipeline does not require `tshark` or `tcpdump` for normal execution.
- `libpcap-dev` is a build-time candidate rather than a confirmed runtime dependency; it should be removed only after a clean container build verifies that `scapy` still installs successfully in `python:3.10-slim`.

### Python dependency consolidation findings

- `console/backend` is the only service still using `requests`.
- `edge-agent` and `central-agent` already use `httpx`.
- `aiofiles` and `python-multipart` are genuinely used in `console/backend` and `edge-agent`; they are not immediate removal candidates.

---

## Scope and Success Criteria

### In scope

- Root-level Docker build context slimming
- Service-level Docker build context narrowing where possible
- `llm-service` migration from source compilation to prebuilt runtime delivery
- `edge-agent` system-package slimming
- `console/backend` HTTP client consolidation (`requests` -> `httpx`)
- Build/packaging contract tests to prevent regression

### Out of scope

- Model behavior changes
- Traffic tokenization algorithm changes
- Reworking application APIs
- Replacing `scapy` or `scikit-learn`
- Removing local model/data directories from developer workflows

### Done means

- No service image build depends on `TrafficLLM-master`, `.venv`, `.git`, or `node_modules` entering Docker context
- `llm-service` no longer performs `git clone` or `cmake --build` during normal image build
- `edge-agent` no longer installs `tshark` / `tcpdump`
- `console/backend` no longer depends on `requests`
- Contract tests exist for the slimming rules

---

### Task 1: Add repo-level slimming guardrails for Docker build context

**Files:**
- Create: `.dockerignore`
- Create: `tests/test_container_slimming_contracts.py`
- Modify: `docker-compose.yml`
- Test: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Write the failing contract test for ignored heavy paths and service build contexts**

```python
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCKERIGNORE = ROOT / ".dockerignore"
COMPOSE = ROOT / "docker-compose.yml"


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
```

- [ ] **Step 2: Run the new contract test and verify it fails**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- FAIL because `.dockerignore` does not exist yet
- FAIL because compose still uses repo-root context for multiple services

- [ ] **Step 3: Add `.dockerignore` and narrow build contexts**

```dockerignore
.git
.venv
__pycache__/
*.pyc
*.pyo
*.pyd
.pytest_cache/
.mypy_cache/
console/frontend/node_modules
TrafficLLM-master
qwen3.5-0.8b
edge-agent/uploads
edge-agent/uploads-edge2
edge-agent/uploads-edge3
data/test_traffic
!data/test_traffic/demo_show
```

```yaml
# docker-compose.yml
edge-agent:
  build:
    context: ./edge-agent
    dockerfile: Dockerfile

edge-agent-edge2:
  build:
    context: ./edge-agent
    dockerfile: Dockerfile

edge-agent-edge3:
  build:
    context: ./edge-agent
    dockerfile: Dockerfile

svm-filter-service:
  build:
    context: ./svm-filter-service
    dockerfile: Dockerfile

central-agent:
  build:
    context: ./central-agent
    dockerfile: Dockerfile

llm-service:
  build:
    context: ./llm-service
    dockerfile: Dockerfile
```

- [ ] **Step 4: Run the contract test again**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- PASS

- [ ] **Step 5: Commit the P0 build-context guardrails**

```bash
rtk git add .dockerignore docker-compose.yml tests/test_container_slimming_contracts.py
rtk git commit -m "chore(build): shrink docker build contexts"
```

---

### Task 2: Align Dockerfiles with service-local build contexts

**Files:**
- Modify: `edge-agent/Dockerfile`
- Modify: `central-agent/Dockerfile`
- Modify: `svm-filter-service/Dockerfile`
- Modify: `console/Dockerfile`
- Test: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Extend the failing contract test for service-local COPY paths**

```python
EDGE_DOCKERFILE = ROOT / "edge-agent" / "Dockerfile"
CENTRAL_DOCKERFILE = ROOT / "central-agent" / "Dockerfile"
SVM_DOCKERFILE = ROOT / "svm-filter-service" / "Dockerfile"


def test_service_dockerfiles_use_local_copy_paths():
    assert "COPY requirements.txt" in EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in EDGE_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY requirements.txt" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in CENTRAL_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY requirements.txt" in SVM_DOCKERFILE.read_text(encoding="utf-8")
    assert "COPY app/ ./app/" in SVM_DOCKERFILE.read_text(encoding="utf-8")
```

- [ ] **Step 2: Run the contract test to verify it fails**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- FAIL because current Dockerfiles still copy paths like `edge-agent/requirements.txt` from repo-root context

- [ ] **Step 3: Update Dockerfiles to match local contexts**

```dockerfile
# edge-agent/Dockerfile
COPY requirements.txt .
COPY app/ ./app/
```

```dockerfile
# central-agent/Dockerfile
COPY requirements.txt ./
COPY app/ ./app/
```

```dockerfile
# svm-filter-service/Dockerfile
COPY requirements.txt .
COPY app/ ./app/
COPY models/ ./models/
```

```dockerfile
# console/Dockerfile
# Keep repo-root context because the image also needs demo samples from data/test_traffic/demo_show,
# but rely on the new root .dockerignore so the build no longer tars heavy ignored directories.
```

- [ ] **Step 4: Re-run the contract test**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- PASS

- [ ] **Step 5: Commit the Dockerfile context alignment**

```bash
rtk git add edge-agent/Dockerfile central-agent/Dockerfile svm-filter-service/Dockerfile tests/test_container_slimming_contracts.py
rtk git commit -m "refactor(build): align dockerfiles with local contexts"
```

---

### Task 3: Replace llm-service source compilation with a pinned prebuilt runtime path

**Files:**
- Modify: `llm-service/Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `llm-service/README.md`
- Create: `llm-service/vendor/.gitignore`
- Create: `llm-service/vendor/README.md`
- Test: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Add the failing contract test for prebuilt llm-service packaging**

```python
LLM_DOCKERFILE = ROOT / "llm-service" / "Dockerfile"


def test_llm_service_dockerfile_uses_prebuilt_binary_path():
    text = LLM_DOCKERFILE.read_text(encoding="utf-8")

    assert "git clone" not in text
    assert "cmake --build" not in text
    assert "COPY vendor/llama-server" in text
```

- [ ] **Step 2: Run the llm-service contract test and verify it fails**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- FAIL because current Dockerfile still clones and compiles `llama.cpp`

- [ ] **Step 3: Rebuild llm-service around a pre-staged binary artifact**

```dockerfile
# llm-service/Dockerfile
ARG UBUNTU_VERSION=22.04

FROM ubuntu:${UBUNTU_VERSION}

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 llm \
    && useradd --uid 1000 --gid llm --shell /bin/bash --create-home llm

COPY vendor/llama-server /usr/local/bin/llama-server
COPY healthcheck.sh /healthcheck.sh

RUN test -f /usr/local/bin/llama-server \
    && chmod +x /usr/local/bin/llama-server \
    && chmod +x /healthcheck.sh \
    && mkdir -p /models \
    && chown -R llm:llm /models /healthcheck.sh

USER llm

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD ["/healthcheck.sh"]

ENTRYPOINT ["/usr/local/bin/llama-server"]
CMD ["--help"]
```

```gitignore
# llm-service/vendor/.gitignore
*
!.gitignore
!README.md
```

```markdown
# llm-service/vendor/README.md

Place the pinned prebuilt `llama-server` binary here before building the image.

Required filename:
- `llama-server`

Required properties:
- linux/amd64 executable
- built from the approved pinned llama.cpp server version for this repo
- checksum recorded in release notes or internal artifact metadata

This file is intentionally not stored in git. The repo only stores the contract for where the artifact must live.
```

- [ ] **Step 4: Update compose and docs to match the prebuilt path**

```yaml
# docker-compose.yml
llm-service:
  build:
    context: ./llm-service
    dockerfile: Dockerfile
```

```markdown
# llm-service/README.md
- Remove “git clone + cmake build” language.
- Document that the image now copies a pinned prebuilt `vendor/llama-server` binary.
- Record that the old `ghcr.io/ggerganov/...` namespace is obsolete and that remote prebuilt image use should only happen through a pinned internal mirror if adopted later.
```

- [ ] **Step 5: Verify the contract test passes**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- PASS

- [ ] **Step 6: Commit the llm-service prebuilt runtime switch**

```bash
rtk git add llm-service/Dockerfile llm-service/README.md llm-service/vendor/.gitignore llm-service/vendor/README.md docker-compose.yml tests/test_container_slimming_contracts.py
rtk git commit -m "refactor(llm): replace source build with prebuilt runtime artifact"
```

---

### Task 4: Remove unused edge-agent system packages

**Files:**
- Modify: `edge-agent/Dockerfile`
- Test: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Add the failing contract test for unused system packages**

```python
def test_edge_agent_dockerfile_omits_unused_packet_cli_tools():
    text = EDGE_DOCKERFILE.read_text(encoding="utf-8")

    assert "tshark" not in text
    assert "tcpdump" not in text
```

- [ ] **Step 2: Run the contract test and verify it fails**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- FAIL because `edge-agent/Dockerfile` still installs `tshark` and `tcpdump`

- [ ] **Step 3: Remove obvious unused tools first, keep build-time validation for libpcap-dev**

```dockerfile
# edge-agent/Dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpcap-dev \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean
```

- [ ] **Step 4: Verify edge-agent Python tests still pass**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest edge-agent/tests/test_pipeline_reporting.py edge-agent/tests/test_traffic_tokenizer.py -q
```

Expected:

- PASS

- [ ] **Step 5: Trial-remove `libpcap-dev` in a throwaway build and decide**

Run:

```bash
rtk env DOCKER_BUILDKIT=0 docker build -f edge-agent/Dockerfile ./edge-agent
```

Expected:

- If build passes, remove `libpcap-dev` in a follow-up patch and extend the contract test.
- If build fails during `pip install scapy`, keep `libpcap-dev` and note in docs that it remains a justified build-time dependency.
```

- [ ] **Step 6: Commit the edge-agent package slimming**

```bash
rtk git add edge-agent/Dockerfile tests/test_container_slimming_contracts.py
rtk git commit -m "chore(edge-agent): remove unused packet cli dependencies"
```

---

### Task 5: Consolidate console/backend HTTP client dependencies

**Files:**
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/requirements.txt`
- Modify: `console/backend/tests/test_control_plane.py`
- Test: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Add or update a failing backend test to lock HTTP client behavior**

```python
def test_post_network_analyze_forwards_selected_edge_ids(self):
    ...
```

Use an existing backend API test that exercises `central_client` calls so the refactor preserves behavior while switching implementation from `requests` to `httpx`.

- [ ] **Step 2: Run the backend suite before refactor**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
```

Expected:

- PASS on baseline before client swap

- [ ] **Step 3: Replace `requests` with `httpx`**

```python
# console/backend/app/central_client.py
import httpx


class CentralAgentClient:
    def _get(self, path: str):
        response = httpx.get(f"{self.base_url}{path}", timeout=30)
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, payload: dict | None = None):
        response = httpx.post(f"{self.base_url}{path}", json=payload or {}, timeout=120)
        response.raise_for_status()
        return response.json()
```

```text
# console/backend/requirements.txt
fastapi==0.109.0
uvicorn[standard]==0.27.0
python-multipart==0.0.6
httpx==0.26.0
aiofiles==23.2.1
```

- [ ] **Step 4: Re-run backend tests**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
```

Expected:

- PASS

- [ ] **Step 5: Commit the HTTP client consolidation**

```bash
rtk git add console/backend/app/central_client.py console/backend/app/main.py console/backend/requirements.txt console/backend/tests/test_control_plane.py
rtk git commit -m "refactor(console): standardize on httpx"
```

---

## Verification Matrix

Run the full slimming verification set after all tasks:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py edge-agent/tests/test_traffic_tokenizer.py edge-agent/tests/test_pipeline_reporting.py -q
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
rtk docker compose config
```

If a prebuilt `llama-server` artifact has been staged, also run:

```bash
rtk env DOCKER_BUILDKIT=0 docker build -f llm-service/Dockerfile ./llm-service
rtk env DOCKER_BUILDKIT=0 docker build -f edge-agent/Dockerfile ./edge-agent
```

Expected:

- Contract tests PASS
- backend tests PASS
- compose config renders cleanly
- `llm-service` build contains no source compilation
- `edge-agent` build succeeds without `tshark` / `tcpdump`

---

## Risks and Decision Gates

- The largest startup drag is build context, not git history; `.dockerignore` and narrower service contexts should land first.
- `llm-service` should not move from “source compile” to “remote mutable image tag.” If a remote prebuilt image is adopted later, it must be digest-pinned and ideally mirrored internally.
- `libpcap-dev` should be removed only after a real clean image build proves it unnecessary.
- `uvicorn[standard]` extras are not part of this first slimming pass; they should only be removed after confirming no runtime dependence on `uvloop`, `httptools`, or watch-related extras in production images.

---

## Self-Review

- Spec coverage: This plan covers P0 build-context slimming, P1 llm prebuilt runtime replacement, and P2 runtime/package consolidation.
- Placeholder scan: The plan names concrete files, commands, and validation paths; the only conditional branch is the justified `libpcap-dev` keep/remove gate, which requires a real build experiment.
- Type consistency: Paths and component ownership align with the current repo layout and measured hotspots from this investigation.
