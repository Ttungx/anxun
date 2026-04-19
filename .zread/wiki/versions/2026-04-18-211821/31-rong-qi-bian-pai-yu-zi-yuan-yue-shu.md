探微系统采用 Docker Compose 编排五容器微服务架构，通过精细化的资源约束、健康检查机制和构建优化策略，在边缘计算场景下实现资源效率与检测性能的平衡。本文档详细阐述容器编排的设计原理、资源分配策略、构建优化契约以及多场景部署模式，为运维人员提供容器化部署的最佳实践参考。

## 容器架构拓扑

系统采用分层服务架构，包含三类核心角色：**边缘检测层**负责流量分析与威胁识别，**模型服务层**提供共享推理能力，**控制台层**实现用户交互与跨层协调。所有服务通过 `tanwei-internal` 桥接网络互联，形成内部隔离的微服务拓扑。

```mermaid
graph TB
    subgraph Console Layer
        Console[console<br/>端口: 3000<br/>内存: 512MB]
    end
    
    subgraph Central Layer
        CentralAgent[central-agent<br/>端口: 8003<br/>内存: 512MB]
    end
    
    subgraph Edge Layer
        Edge1[edge-agent edge1<br/>端口: 8002<br/>内存: 500MB]
        Edge2[edge-agent edge2<br/>端口: 8004<br/>内存: 500MB]
        Edge3[edge-agent edge3<br/>端口: 8005<br/>内存: 500MB]
    end
    
    subgraph Model Services
        SVM[svm-filter-service<br/>端口: 8001<br/>内存: 300MB]
        ModelService[central-edge-model-service<br/>端口: 8090<br/>内存: 4GB + GPU]
    end
    
    Console -->|用户请求| Edge1
    Console -->|跨区域分析| CentralAgent
    Edge1 -->|上报事件| CentralAgent
    Edge2 -->|上报事件| CentralAgent
    Edge3 -->|上报事件| CentralAgent
    Edge1 -->|SVM初筛| SVM
    Edge2 -->|SVM初筛| SVM
    Edge3 -->|SVM初筛| SVM
    Edge1 -->|分类推理| ModelService
    Edge2 -->|分类推理| ModelService
    Edge3 -->|分类推理| ModelService
```

架构的核心设计原则包括：**服务隔离边界**确保各容器职责清晰，`svm-filter-service` 仅作为第一级漏斗提供微秒级初筛，`central-edge-model-service` 收口 vLLM 与 HuggingFace 权重依赖，避免每个 edge 实例重复加载模型；**资源分级约束**根据服务重要性与负载特征分配差异化内存限额，从 300MB（SVM 服务）到 4GB（模型服务）形成弹性资源池；**健康检查级联**通过 `depends_on.condition: service_healthy` 建立启动依赖链，edge-agent 必须等待上游模型服务健康后才启动，避免冷启动期间请求失败。

Sources: [docker-compose.yml](docker-compose.yml#L1-L328)

## 资源约束配置

各服务通过 `deploy.resources` 字段定义 CPU 与内存的硬限制和预留量，确保系统在高负载下不会因资源争抢导致雪崩。资源约束遵循**最小必要原则**，为轻量级服务（如 SVM 过滤器）分配 300MB 内存上限，为 GPU 推理服务分配 4GB 内存与独占 GPU 设备。

| 服务 | CPU 限制 | 内存限制 | CPU 预留 | 内存预留 | 特殊资源 | 启动依赖 |
|------|----------|----------|----------|----------|----------|----------|
| central-edge-model-service | 4 核 | 4096MB | 2 核 | 2048MB | NVIDIA GPU × 1 | 无（基础服务） |
| svm-filter-service | - | 300MB | - | 128MB | 无 | 无（基础服务） |
| edge-agent | - | 500MB | - | 256MB | 无 | model-service + svm |
| edge-agent-edge2 | - | 500MB | - | 256MB | 无 | model-service + svm |
| edge-agent-edge3 | - | 500MB | - | 256MB | 无 | model-service + svm |
| console | - | 512MB | - | 256MB | 无 | edge-agent |
| central-agent | - | 512MB | - | 256MB | 无 | 无 |

资源约束的设计依据包括：**SVM 过滤器 300MB 上限**基于内存分析测试验证，scikit-learn 模型加载后占用约 50MB，预留 250MB 作为推理缓冲，确保在 32 维特征向量输入下延迟 < 1ms；**edge-agent 500MB 上限**考虑到流重组、证据缓存和 LLM 客户端并发请求的内存开销，`EVIDENCE_CACHE_TTL_SECONDS=900` 期间缓存的流量切片和 Token 序列占主要内存；**模型服务 4GB + GPU** 需容纳 vLLM 运行时、模型权重（Qwen3.5-0.8B 约 1.6GB）和 KV Cache，`VLLM_GPU_MEMORY_UTILIZATION=0.8` 确保显存利用不超限。

Sources: [docker-compose.yml](docker-compose.yml#L27-L40), [docker-compose.yml](docker-compose.yml#L51-L56), [docker-compose.yml](docker-compose.yml#L90-L93), [docker-compose.yml](docker-compose.yml#L261-L265)

## 健康检查机制

每个服务配置了差异化的健康检查参数，通过 HTTP 探测 `/health` 端点判断容器就绪状态。健康检查的**启动延迟**和**超时阈值**根据服务初始化耗时调整，GPU 推理服务需要 180 秒启动窗口加载模型权重到显存。

| 服务 | 检查命令 | 检查间隔 | 超时 | 启动延迟 | 重试次数 | 就绪条件 |
|------|----------|----------|------|----------|----------|----------|
| central-edge-model-service | Python 脚本检测上游就绪 | 30s | 10s | **180s** | 3 | vLLM 服务启动完成 |
| svm-filter-service | `curl -f http://localhost:8001/health` | 30s | 5s | 10s | 3 | FastAPI 启动 |
| edge-agent | `curl -f http://localhost:8002/health` | 30s | 10s | 15s | 3 | 依赖服务就绪 |
| console | `curl -f http://localhost:8000/health` | 30s | 10s | 10s | 3 | 后端启动 |
| central-agent | `curl -f http://localhost:8003/health` | 30s | 10s | 10s | 3 | 数据库初始化 |

**模型服务健康检查**采用两层检测策略：外层 Docker 健康检查通过 Python 脚本访问 `http://localhost:8090/health` 并验证 `upstream_ready` 字段，内层 FastAPI 应用在 `/health` 端点中探测 vLLM 进程状态，确保模型服务真正可用后才标记为健康。这种**双重就绪验证**避免 vLLM 进程启动但模型未加载完成的中间状态被误判为健康。

Sources: [docker-compose.yml](docker-compose.yml#L43-L48), [central-edge-model-service/start.sh](central-edge-model-service/start.sh#L1-L45)

## 构建优化契约

系统通过 **BuildKit 语法**、**多阶段构建**、**缓存挂载**和**构建上下文裁剪**四项优化策略，将镜像体积和构建时间控制在合理范围。所有 Dockerfile 声明 `# syntax=docker/dockerfile:1.7` 启用 BuildKit 前端，解锁 `--mount=type=cache` 等高级特性。

### 镜像构建策略

```dockerfile
# BuildKit 缓存挂载示例（所有 Python 服务）
# syntax=docker/dockerfile:1.7
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements.txt
```

**缓存挂载机制**确保 pip 依赖层在多次构建间复用，避免每次构建重新下载 `fastapi`、`uvicorn`、`scikit-learn` 等包。测试契约 `test_python_service_dockerfiles_enable_buildkit_pip_cache_mounts` 强制所有 Python 服务 Dockerfile 包含此优化。对于前端构建，Console Dockerfile 使用 `--mount=type=cache,target=/root/.npm` 缓存 npm 依赖，并通过**多阶段构建**分离 Node.js 编译环境与 Python 运行环境：

```dockerfile
# Stage 1: Node.js 编译前端
FROM node:20-alpine AS frontend-builder
RUN npm run build

# Stage 2: Python 运行后端 + 静态文件
FROM python:3.10-slim
COPY --from=frontend-builder /app/frontend/dist ./static
```

**构建上下文裁剪**通过 `.dockerignore` 排除非必要文件：`TrafficLLM-master`（大型模型目录）、`.venv`（本地虚拟环境）、`console/frontend/node_modules`（前端依赖）、`model`（模型权重通过卷挂载）均被排除，避免构建上下文膨胀。测试契约 `test_dockerignore_excludes_heavy_non_runtime_directories` 验证关键排除项存在。

Sources: [edge-agent/Dockerfile](edge-agent/Dockerfile#L1-L53), [console/Dockerfile](console/Dockerfile#L1-L74), [.dockerignore](.dockerignore#L1-L17), [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L44-L76)

### 服务构建配置对比

| 服务 | 基础镜像 | 系统依赖 | 构建上下文 | 特殊处理 |
|------|----------|----------|------------|----------|
| central-edge-model-service | python:3.12-slim-bookworm | gcc, g++ (Triton 编译) | ./central-edge-model-service | vLLM 需要 C++ 编译器 |
| svm-filter-service | python:3.10-slim | libgomp1 (OpenMP) | ./svm-filter-service | 最小依赖 |
| edge-agent | python:3.10-slim | libpcap-dev (Scapy), curl | ./edge-agent | 禁止重型 ML 框架 |
| central-agent | python:3.10-slim | curl | ./central-agent | 轻量级中心服务 |
| console | python:3.10-slim + node:20-alpine | curl | . (根目录) | 多阶段构建 |

**依赖框架约束**在 `edge-agent/requirements.txt` 中显式声明：`# 严格禁止 PyTorch、TensorFlow 等重型框架`。测试契约 `test_service_dockerfiles_use_local_copy_paths` 确保所有服务 Dockerfile 使用相对路径复制（`COPY requirements.txt ./`），避免构建上下文过宽。

Sources: [edge-agent/requirements.txt](edge-agent/requirements.txt#L1-L25), [svm-filter-service/requirements.txt](svm-filter-service/requirements.txt#L1-L19), [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L33-L41)

## 多边缘部署模式

系统支持四种部署模式，通过 Docker Compose **Profiles 机制**动态启用多 Edge 实例。单 Edge 模式适用于边缘闭环验证，多 Edge 模式用于跨区域协同测试。

### 部署模式矩阵

| 模式 | 命令 | 服务清单 | 适用场景 |
|------|------|----------|----------|
| 模式 A：边缘闭环 | `docker compose up -d central-edge-model-service svm-filter-service edge-agent console` | 4 容器 | 边缘检测链路验证，无需中心研判 |
| 模式 B：完整三层 | `docker compose up -d` | 5 容器（默认 profile） | 开发调试，完整端云协同 |
| 模式 C：多 Edge 联调 | `docker compose --profile multi-edge up -d` | 7 容器（edge1/2/3） | 跨区域关联、广播对比测试 |
| 模式 D：目标形态 | 规划中 | 本地 LLM 替代外部 API | 生产部署（算力充足时） |

**多 Edge Profile 配置**在 docker-compose.yml 中通过 `profiles: ["multi-edge"]` 标记 edge2 和 edge3 实例，这些服务默认不启动，仅在显式指定 `--profile multi-edge` 时激活。三个 Edge 实例共享 `svm-filter-service` 和 `central-edge-model-service`，通过不同的 `EDGE_ID` 环境变量（`edge1`、`edge2`、`edge3`）和独立的端口映射（8002、8004、8005）实现逻辑隔离。

Sources: [docker-compose.yml](docker-compose.yml#L96-L180), [docs/references/deployment.md](docs/references/deployment.md#L84-L131)

### GPU 资源预留

模型服务通过 Docker Compose **设备预留语法**声明 NVIDIA GPU 需求：

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

此配置确保容器启动时获得独占 GPU 访问权限，`VLLM_GPU_MEMORY_UTILIZATION=0.8` 环境变量控制 vLLM 显存占用上限，避免容器进程耗尽宿主机显存。测试契约 `test_central_edge_model_service_reserves_nvidia_gpu_for_vllm` 验证设备预留配置存在。

Sources: [docker-compose.yml](docker-compose.yml#L35-L40), [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L222-L230)

## 数据持久化策略

系统通过 Docker 卷和绑定挂载实现数据持久化，区分**运行时工作目录**（临时性）和**长期归档数据**（持久化）。

### 卷与挂载配置

| 挂载类型 | 源路径 | 目标路径 | 读写权限 | 用途 |
|----------|--------|----------|----------|------|
| 绑定挂载 | ./model | /models | 只读 | 模型权重（共享） |
| 绑定挂载 | ./svm-filter-service/models | /app/models | 只读 | SVM 模型文件 |
| 绑定挂载 | ./edge-agent/uploads | /app/uploads | 读写 | 流切片临时存储 |
| 绑定挂载 | ./edge-agent/uploads-edge2 | /app/uploads | 读写 | Edge2 临时存储 |
| 绑定挂载 | ./edge-agent/uploads-edge3 | /app/uploads | 读写 | Edge3 临时存储 |
| 绑定挂载 | ./data/test_traffic/demo_show | /app/demo-samples | 只读 | 演示样本 |
| 命名卷 | central-agent-data | /app/data | 读写 | 中心数据库归档 |

**只读模型挂载**确保模型权重不被容器进程意外修改，多 Edge 实例共享同一份模型文件（`./model:/models:ro`）。**命名卷持久化** central-agent 数据库（包含 reports、cases、corrections 表），容器删除后数据不丢失。测试契约 `test_compose_uses_central_edge_model_service_for_edge_classification` 验证模型卷挂载路径正确。

Sources: [docker-compose.yml](docker-compose.yml#L15-L18), [docker-compose.yml](docker-compose.yml#L324-L328), [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L120-L136)

## 网络隔离与服务发现

所有服务接入 `tanwei-internal` 桥接网络，通过 Docker 内置 DNS 实现服务发现。网络配置声明 `internal: false` 允许控制台端口 3000 映射到宿主机，供外部浏览器访问。

### 服务通信白名单

| 调用方 | 被调用方 | 网络别名 | 端口 | 协议 |
|--------|----------|----------|------|------|
| console | edge-agent | tanwei-edge-agent | 8002 | HTTP |
| console | central-agent | tanwei-central-agent | 8003 | HTTP |
| edge-agent | svm-filter-service | tanwei-svm-filter | 8001 | HTTP |
| edge-agent | central-edge-model-service | tanwei-central-edge-model-service | 8090 | HTTP |
| edge-agent | central-agent | tanwei-central-agent | 8003 | HTTP |
| central-agent | edge-agent（回拉证据） | 按配置映射 | 8002 | HTTP |

**服务别名**由 Docker Compose 自动生成，格式为容器名或服务名。edge-agent 通过 `CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090` 环境变量引用模型服务，Docker DNS 解析该主机名到对应容器的内部 IP。这种**内部通信闭环**确保边缘检测链路不暴露到公网，仅 console 的 3000 端口对外开放。

Sources: [docker-compose.yml](docker-compose.yml#L314-L328), [docs/references/deployment.md](docs/references/deployment.md#L31-L59)

## 容器瘦身测试契约

`tests/test_container_slimming_contracts.py` 定义了 21 项测试契约，验证 Dockerfile、docker-compose.yml 和 .dockerignore 的优化配置正确性。这些测试作为**持续集成门禁**，防止回归到非优化构建模式。

### 关键测试契约

| 测试名称 | 验证目标 | 约束类型 |
|----------|----------|----------|
| `test_dockerignore_excludes_heavy_non_runtime_directories` | .dockerignore 排除 TrafficLLM-master、.venv、node_modules | 构建上下文裁剪 |
| `test_compose_uses_narrow_build_contexts_for_service_images` | 所有服务使用窄构建上下文（如 `./edge-agent`） | 构建上下文裁剪 |
| `test_service_dockerfiles_use_local_copy_paths` | 所有 Dockerfile 使用 `COPY requirements.txt ./` 相对路径 | 构建优化 |
| `test_python_service_dockerfiles_enable_buildkit_pip_cache_mounts` | 所有 Python 服务启用 BuildKit pip 缓存挂载 | 构建优化 |
| `test_console_frontend_dockerfile_uses_npm_cache_mount` | Console 前端启用 npm 缓存挂载 | 构建优化 |
| `test_edge_agent_dockerfile_omits_unused_packet_cli_tools` | edge-agent 不安装 tshark、tcpdump | 镜像瘦身 |
| `test_compose_keeps_adapter_slots_reserved_but_disabled_by_default` | adapter 插槽预留但默认关闭 | 配置正确性 |
| `test_central_edge_model_service_healthcheck_waits_for_real_upstream_readiness` | 模型服务健康检查验证 vLLM 就绪 | 健康检查正确性 |

这些测试契约确保**容器化最佳实践**被严格执行，每次构建镜像时自动验证资源约束、依赖隔离和启动依赖链的正确性。运行 `pytest tests/test_container_slimming_contracts.py` 可快速验证编排配置的合规性。

Sources: [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L1-L250)

## 运维检查清单

系统启动后，通过健康检查端点验证各服务就绪状态：

```bash
# 基础健康检查
curl -s http://localhost:3000/health    # Console
curl -s http://localhost:8002/health    # Edge Agent
curl -s http://localhost:8001/health    # SVM Filter
curl -s http://localhost:8090/health    # Model Service
curl -s http://localhost:8003/health    # Central Agent

# 验证模型服务上游就绪（关键）
curl -s http://localhost:8090/health | jq '.upstream_ready'
# 预期输出: true
```

**容器状态检查**使用 `docker compose ps` 确认所有服务处于 `healthy` 状态。GPU 验证使用 `docker exec tanwei-central-edge-model-service nvidia-smi` 确认容器内可见 GPU 设备。多 Edge 联调模式下，需额外验证 edge2 和 edge3 的健康状态及 `EDGE_CONTEXT_URL_MAP` 环境变量配置正确。

Sources: [docs/references/deployment.md](docs/references/deployment.md#L132-L159), [docs/比赛文档/系统架构与部署说明.md](docs/比赛文档/系统架构与部署说明.md#L63-L82)

---

**下一步阅读**：容器编排完成后，需了解服务间的失败隔离与降级策略，建议继续阅读 [失败隔离与降级策略](32-shi-bai-ge-chi-yu-jiang-ji-ce-lue)。如需了解数据持久化的具体机制，可参考 [数据持久化与备份策略](33-shu-ju-chi-jiu-hua-yu-bei-fen-ce-lue)。性能约束的量化指标详见 [延迟与带宽压降目标](34-yan-chi-yu-dai-kuan-ya-jiang-mu-biao)。