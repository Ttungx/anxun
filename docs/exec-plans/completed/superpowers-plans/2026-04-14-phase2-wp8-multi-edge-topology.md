# Phase 2 WP-8 Multi-Edge Topology and Deployment Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an optional multi-edge deployment topology that brings up edge2 and edge3 alongside the existing stack, documents how central-agent maps those edges for follow-up retrieval, and verifies the repo keeps those deployment contracts visible.

**Architecture:** Keep the current single-edge default path intact in `docker-compose.yml`, and add a `multi-edge` profile for extra edge-agent services rather than replacing the baseline stack. Use a lightweight repo-level regression test to lock the compose/profile names and documentation examples, then update deployment docs and the README so operators can actually launch the Phase 2 topology.

**Tech Stack:** Docker Compose, FastAPI service env wiring, Python `unittest`, Markdown docs

---

### Task 1: Add a repo-level regression test for the multi-edge deployment contract

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/test_phase2_multi_edge_deployment.py`
- Test: `tests/test_phase2_multi_edge_deployment.py`

- [x] **Step 1: Write the failing test package marker**

```python
# tests/__init__.py
```

- [x] **Step 2: Write the failing deployment contract test**

```python
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "docker-compose.yml"
DEPLOYMENT_DOC = ROOT / "docs/references/deployment.md"
README = ROOT / "README.md"


class Phase2MultiEdgeDeploymentTests(unittest.TestCase):
    def test_compose_declares_multi_edge_profile_services(self):
        text = COMPOSE.read_text(encoding="utf-8")

        self.assertIn("edge-agent-edge2:", text)
        self.assertIn("edge-agent-edge3:", text)
        self.assertIn("profiles:", text)
        self.assertIn('"multi-edge"', text)

    def test_deployment_doc_describes_multi_edge_startup_and_context_map(self):
        text = DEPLOYMENT_DOC.read_text(encoding="utf-8")

        self.assertIn("docker compose --profile multi-edge up -d", text)
        self.assertIn(
            "EDGE_CONTEXT_URL_MAP='{"
            '"edge1":"http://edge-agent:8002",'
            '"edge2":"http://edge-agent-edge2:8002",'
            '"edge3":"http://edge-agent-edge3:8002"'
            "}'",
            text,
        )

    def test_readme_mentions_phase2_multi_edge_profile(self):
        text = README.read_text(encoding="utf-8")

        self.assertIn("multi-edge", text)
        self.assertIn("edge-agent-edge2", text)
        self.assertIn("edge-agent-edge3", text)
```

- [x] **Step 3: Run the new test to verify it fails**

Run: `python3 -m unittest tests.test_phase2_multi_edge_deployment -v`
Expected: FAIL because `docker-compose.yml`, `docs/references/deployment.md`, and `README.md` do not yet mention the `multi-edge` profile or the extra edge-agent services.

- [x] **Step 4: Commit the failing test scaffold** (consolidated into the final WP-8 commit)

```bash
git add tests/__init__.py tests/test_phase2_multi_edge_deployment.py
git commit -m "test: lock multi-edge deployment contract"
```

### Task 2: Add the optional `multi-edge` profile to `docker-compose.yml`

**Files:**
- Modify: `docker-compose.yml`
- Test: `tests/test_phase2_multi_edge_deployment.py`

- [x] **Step 1: Implement the minimal compose changes for `edge-agent-edge2` and `edge-agent-edge3`**

```yaml
  edge-agent-edge2:
    build:
      context: .
      dockerfile: edge-agent/Dockerfile
    container_name: tanwei-edge-agent-edge2
    profiles: ["multi-edge"]
    ports:
      - "8004:8002"
    volumes:
      - ../../TrafficLLM-master:/app/TrafficLLM:ro
      - ./edge-agent/uploads-edge2:/app/uploads
    environment:
      - SVM_SERVICE_URL=http://svm-filter-service:8001
      - LLM_SERVICE_URL=http://llm-service:8080
      - MAX_TIME_WINDOW=60
      - MAX_PACKET_COUNT=10
      - MAX_TOKEN_LENGTH=690
      - LOG_LEVEL=INFO
      - CENTRAL_AGENT_URL=http://central-agent:8003
      - CENTRAL_AGENT_TIMEOUT_SECONDS=5
      - EDGE_ID=edge2
    depends_on:
      llm-service:
        condition: service_healthy
      svm-filter-service:
        condition: service_healthy
    deploy:
      resources:
        limits:
          memory: 500M
        reservations:
          memory: 256M
    networks:
      - tanwei-internal
    restart: "no"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8002/health"]
      interval: 30s
      timeout: 10s
      start_period: 15s
      retries: 3

  edge-agent-edge3:
    build:
      context: .
      dockerfile: edge-agent/Dockerfile
    container_name: tanwei-edge-agent-edge3
    profiles: ["multi-edge"]
    ports:
      - "8005:8002"
    volumes:
      - ../../TrafficLLM-master:/app/TrafficLLM:ro
      - ./edge-agent/uploads-edge3:/app/uploads
    environment:
      - SVM_SERVICE_URL=http://svm-filter-service:8001
      - LLM_SERVICE_URL=http://llm-service:8080
      - MAX_TIME_WINDOW=60
      - MAX_PACKET_COUNT=10
      - MAX_TOKEN_LENGTH=690
      - LOG_LEVEL=INFO
      - CENTRAL_AGENT_URL=http://central-agent:8003
      - CENTRAL_AGENT_TIMEOUT_SECONDS=5
      - EDGE_ID=edge3
    depends_on:
      llm-service:
        condition: service_healthy
      svm-filter-service:
        condition: service_healthy
    deploy:
      resources:
        limits:
          memory: 500M
        reservations:
          memory: 256M
    networks:
      - tanwei-internal
    restart: "no"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8002/health"]
      interval: 30s
      timeout: 10s
      start_period: 15s
      retries: 3
```

- [x] **Step 2: Add the uploads volumes for the extra edge agents**

```yaml
volumes:
  uploads:
  uploads-edge2:
  uploads-edge3:
  central-agent-data:
```

- [x] **Step 3: Re-run the deployment contract test**

Run: `python3 -m unittest tests.test_phase2_multi_edge_deployment -v`
Expected: still FAIL, but now only on the deployment/README assertions because the compose profile services exist.

- [x] **Step 4: Sanity-check the compose graph with Docker Compose**

Run: `docker compose --profile multi-edge config --services`
Expected output includes: `edge-agent`, `edge-agent-edge2`, `edge-agent-edge3`, `central-agent`, `console`, `svm-filter-service`, `llm-service`

- [x] **Step 5: Commit the compose topology change** (consolidated into the final WP-8 commit)

```bash
git add docker-compose.yml
git commit -m "feat: add multi-edge compose profile"
```

### Task 3: Document the Phase 2 startup flow and operator wiring

**Files:**
- Modify: `docs/references/deployment.md`
- Modify: `README.md`
- Modify: `docs/exec-plans/tech-debt.md`
- Test: `tests/test_phase2_multi_edge_deployment.py`

- [x] **Step 1: Update the deployment guide with the multi-edge startup example**

````md
### 5.3 模式 C：Phase 2 多 Edge 联调

用于验证 `Phase 2 - Multi-Edge Collaboration & Ops`：

```bash
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
docker compose --profile multi-edge up -d
```

此模式下：

- `edge-agent` 继续作为 `edge1`
- `edge-agent-edge2` 与 `edge-agent-edge3` 分别作为额外 edge 实例
- `central-agent` 必须能按 `edge_id` 回拉指定 edge 的 context / actions
- `console` 仍通过统一入口展示多 Edge 归档、cases 与 network analysis
````

- [x] **Step 2: Update the README quickstart to mention the optional multi-edge profile**

````md
### 可选：Phase 2 多 Edge 联调

如需验证多 Edge 协同能力，可在准备好 `EDGE_CONTEXT_URL_MAP` 后执行：

```bash
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
docker compose --profile multi-edge up -d
```

额外启用的服务包括 `edge-agent-edge2` 与 `edge-agent-edge3`。
````

- [x] **Step 3: Mark TD-012 as tracked by Phase 2 while still open**

```md
| TD-012 | edge-agent | 多 Edge 实际联动与批量校验路径仍缺少集成 | 中 | 已纳入 `Phase 2` 的 `WP-9` 跟踪；在多 Edge 端云一致性验证完成前保持 open |
```

- [x] **Step 4: Run the deployment contract test and compose service inspection**

Run: `python3 -m unittest tests.test_phase2_multi_edge_deployment -v`
Expected: PASS

Run: `docker compose --profile multi-edge config --services`
Expected output includes: `edge-agent`, `edge-agent-edge2`, `edge-agent-edge3`

- [x] **Step 5: Commit the documentation and tracking updates** (consolidated into the final WP-8 commit)

```bash
git add README.md docs/references/deployment.md docs/exec-plans/tech-debt.md tests/test_phase2_multi_edge_deployment.py tests/__init__.py
git commit -m "docs: document phase 2 multi-edge topology"
```

## Self-Review

- Spec coverage: This plan covers WP-8's deployment topology, operator wiring, documentation, and regression visibility. It does not try to implement WP-9 validation, WP-10 correlation changes, or WP-11 control-plane UI changes.
- Placeholder scan: No `TBD`, `TODO`, or implicit "fill in later" steps remain.
- Type consistency: The plan consistently uses the `multi-edge` profile name, service names `edge-agent-edge2` and `edge-agent-edge3`, and the same `EDGE_CONTEXT_URL_MAP` contract in tests and docs.

---

## 验收修正 (2026-04-14)

### 发现问题

初始实现后验收发现：
1. **阻塞问题**：`central-agent` 未接收 `EDGE_CONTEXT_URL_MAP` 环境变量，导致多 Edge 启动后 central 无法按 edge_id 回拉 context
2. **次要问题**：`uploads-edge2` / `uploads-edge3` 定义了 named volume 但实际使用 bind mount，造成配置不一致

### 修正内容

| 文件 | 修正 |
|------|------|
| `docker-compose.yml` | 在 `central-agent.environment` 中添加 `EDGE_CONTEXT_URL_MAP=${EDGE_CONTEXT_URL_MAP:-}` 透传 |
| `docker-compose.yml` | 删除未使用的 named volume 定义 `uploads-edge2` / `uploads-edge3` |
| `tests/test_phase2_multi_edge_deployment.py` | 新增 `test_central_agent_receives_edge_context_url_map` 测试用例 |
| `tests/test_phase2_multi_edge_deployment.py` | 新增 `test_no_unused_named_volumes` 测试用例 |

### 验证结果

```
$ python3 -m unittest tests.test_phase2_multi_edge_deployment -v
test_central_agent_receives_edge_context_url_map ... ok
test_compose_declares_multi_edge_profile_services ... ok
test_deployment_doc_describes_multi_edge_startup_and_context_map ... ok
test_no_unused_named_volumes ... ok
test_readme_mentions_phase2_multi_edge_profile ... ok
Ran 5 tests - OK

$ EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}' docker compose --profile multi-edge config
# central-agent.environment 包含 EDGE_CONTEXT_URL_MAP 且值正确展开
```

### 状态

- [x] 验收修正完成
