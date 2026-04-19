探微（Tanwei）采用**五容器微服务架构**，通过 Docker Compose 实现一键启动。本文档面向初学者开发者，提供从零到运行的完整配置指南。系统基于 Console-Edge-Central 三层架构设计，通过结构化情报传输实现核心网上行带宽压降超过 70% 的目标，初学者只需理解服务启动顺序与健康检查机制即可快速上手。

## 系统架构概览

探微系统由五个核心服务容器协同工作，形成端云协同的安全分析平台。架构遵循严格的通信边界约束：Console 作为统一控制台入口，Edge-Agent 负责边缘侧五阶段检测闭环，Central-Agent 承担中心侧案件编排与全网研判，SVM-Filter-Service 与 Central-Edge-Model-Service 分别提供微秒级初筛与 LLM 分类推理能力。服务间通过 Docker 内部网络互联，所有服务间通信均通过显式声明的 URL 环境变量配置，确保网络拓扑清晰可控。

```mermaid
graph TB
    subgraph "外部访问层"
        User[管理员浏览器]
    end
    
    subgraph "Docker 内部网络: tanwei-internal"
        Console[Console<br/>React 18 + FastAPI<br/>:3000]
        EdgeAgent[Edge-Agent<br/>五阶段检测编排<br/>:8002]
        CentralAgent[Central-Agent<br/>案件编排与研判<br/>:8003]
        SVMFilter[SVM-Filter-Service<br/>微秒级初筛<br/>:8001]
        ModelService[Central-Edge-Model-Service<br/>vLLM + Qwen3.5-0.8B<br/>:8090]
    end
    
    subgraph "数据持久化"
        Uploads[uploads/<br/>pcap 工作目录]
        CentralDB[central-agent.db<br/>案件与报告归档]
        ModelWeights[model/qwen3.5-0.8b/<br/>HuggingFace 权重]
    end
    
    User -->|Web UI| Console
    Console -->|检测触发| EdgeAgent
    Console -->|案件查询| CentralAgent
    EdgeAgent -->|SVM 初筛| SVMFilter
    EdgeAgent -->|LLM 分类| ModelService
    EdgeAgent -->|结构化情报上报| CentralAgent
    CentralAgent -.->|按需回拉 context| EdgeAgent
    
    EdgeAgent --> Uploads
    CentralAgent --> CentralDB
    ModelService --> ModelWeights
```

**服务启动依赖链**：Central-Edge-Model-Service 必须首先通过健康检查（vLLM ready），随后 SVM-Filter-Service 启动，两者均健康后 Edge-Agent 才会启动，最后 Console 依赖 Edge-Agent 完成启动。Central-Agent 作为独立服务可并行启动。这种依赖设计确保边缘检测链路在模型服务就绪前不会接收流量，避免推理失败。

Sources: [docker-compose.yml](docker-compose.yml#L1-L328), [README.md](README.md#L24-L46)

## 前置条件与硬件要求

初学者在启动系统前需准备以下环境。**硬件资源**方面，开发演示环境建议 4 核 CPU、8GB 内存、20GB 磁盘空间；若需运行完整的端云协同分析，中心节点推荐 8 核 CPU、16GB 内存以支撑后续本地 LLM 模式。**软件版本**要求 Docker 不低于 20.10（推荐 24.0+）、Docker Compose 不低于 2.0（推荐 2.20+）、Linux Kernel 不低于 4.18（推荐 5.10+）。**GPU 环境**是 Central-Edge-Model-Service 运行的必要条件，需要宿主机安装 NVIDIA 显卡驱动、NVIDIA Container Toolkit，并确保 Docker 能正确暴露 GPU 设备。

| 环境类型 | CPU | 内存 | 磁盘 | GPU |
|---------|-----|------|------|-----|
| 开发/演示 | 4 cores | 8 GB | 20 GB | 1× NVIDIA GPU |
| 边缘节点 | 2-4 cores | 2-4 GB | 10-50 GB SSD | 可选 |
| 中心节点（外部 API 模式） | 2+ cores | 2+ GB | 10+ GB | 不需要 |
| 中心节点（本地 LLM 模式） | 8+ cores | 16+ GB | 50+ GB | 1× NVIDIA GPU |

**GPU 环境验证**是初学者最常见的启动障碍。典型失败现象包括 `dependency failed to start`、`Failed to infer device type` 或 `libcuda.so.1: cannot open shared object file`。这些错误均表明 Docker 未正确配置 GPU runtime。验证步骤如下：

```bash
# 1. 验证宿主机 GPU 驱动
nvidia-smi

# 2. 验证 Docker GPU runtime
docker info | grep -A5 Runtimes

# 3. 验证 GPU 可进入容器
docker run --rm --gpus all nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi
```

若第三步失败，需安装 NVIDIA Container Toolkit（Ubuntu 24.04）：

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null

sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

Sources: [docs/references/deployment.md](docs/references/deployment.md#L18-L59), [docs/比赛文档/GPU运行环境与启动排障说明.md](docs/比赛文档/GPU运行环境与启动排障说明.md#L1-L115)

## 模型文件准备

系统依赖 Qwen3.5-0.8B 模型进行流量分类推理。初学者需从 HuggingFace 下载模型权重并放置于指定目录。模型文件作为只读卷挂载至 Central-Edge-Model-Service 容器，路径为 `/models/qwen3.5-0.8b`。vLLM 在容器启动时会加载模型至 GPU 显存，默认占用 80% GPU 内存（可通过 `VLLM_GPU_MEMORY_UTILIZATION` 调节）。

**模型文件目录结构**：

```
/root/anxun/
└── model/
    └── qwen3.5-0.8b/
        ├── config.json
        ├── model-00001.safetensors
        ├── model.safetensors.index.json
        ├── tokenizer.json
        ├── tokenizer_config.json
        └── vocab.json
```

若模型文件缺失或路径错误，Central-Edge-Model-Service 启动时会报错并导致整个服务链无法启动。初学者可通过 `docker logs tanwei-central-edge-model-service` 查看具体错误信息，常见问题包括模型路径不存在、模型文件损坏或格式不兼容。

Sources: [docker-compose.yml](docker-compose.yml#L18-L22), [central-edge-model-service/start.sh](central-edge-model-service/start.sh#L1-L45)

## 一键启动流程

系统提供三步启动流程，初学者无需手动配置复杂的环境变量即可运行完整系统。启动前确保已安装 Docker 与 Docker Compose、GPU 环境已验证、模型文件已准备就绪。

```mermaid
flowchart TD
    Start[开始启动] --> CheckGPU{GPU 环境<br/>验证通过?}
    CheckGPU -->|否| FixGPU[安装 NVIDIA Container Toolkit]
    FixGPU --> CheckGPU
    CheckGPU -->|是| CheckModel{模型文件<br/>已准备?}
    CheckModel -->|否| DownloadModel[下载 Qwen3.5-0.8B<br/>放置于 model/]
    DownloadModel --> CheckModel
    CheckModel -->|是| StartServices[执行<br/>docker-compose up -d]
    StartServices --> WaitHealth{等待服务<br/>健康检查}
    WaitHealth -->|超时| CheckLogs[查看容器日志<br/>排查错误]
    CheckLogs --> FixIssue[修复问题]
    FixIssue --> StartServices
    WaitHealth -->|全部健康| AccessConsole[访问<br/>http://localhost:3000]
    AccessConsole --> VerifyDemo[上传演示样本<br/>验证检测流程]
    VerifyDemo --> End[启动完成]
```

**启动命令**：

```bash
# 1. 进入项目目录
cd /root/anxun

# 2. 启动所有服务（后台模式）
docker compose up -d

# 3. 等待服务就绪（约 3-5 分钟，模型加载耗时）
docker compose ps

# 4. 验证健康状态
curl http://localhost:3000/health
curl http://localhost:8002/health
curl http://localhost:8001/health
curl http://localhost:8090/health
curl http://localhost:8003/health
```

**健康检查响应示例**：

| 服务端点 | 端口 | 健康响应关键字段 |
|---------|------|----------------|
| Console | 3000 | `{"status": "healthy", "service": "console"}` |
| Edge-Agent | 8002 | `{"status": "healthy", "service": "edge-agent"}` |
| SVM-Filter-Service | 8001 | `{"status": "healthy"}` |
| Central-Edge-Model-Service | 8090 | `{"status": "healthy", "upstream_ready": true}` |
| Central-Agent | 8003 | `{"status": "healthy", "external_llm_configured": false}` |

Central-Edge-Model-Service 的健康检查特殊之处在于 `upstream_ready` 字段，只有当 vLLM 真正加载完成模型并准备好推理时，该字段才为 `true`。这是 Edge-Agent 启动的前置条件，确保检测链路不会在模型未就绪时接收请求。

Sources: [README.md](README.md#L48-L97), [docker-compose.yml](docker-compose.yml#L81-L95), [central-edge-model-service/app/main.py](central-edge-model-service/app/main.py#L18-L32)

## 环境变量配置详解

系统提供灵活的环境变量配置机制，初学者使用默认配置即可启动，进阶用户可根据部署场景调整参数。环境变量通过 `docker-compose.yml` 中的 `environment` 段声明，支持 `.env` 文件注入。

### Console 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `EDGE_AGENT_URL` | `http://edge-agent:8002` | Console 到 Edge-Agent 的通信地址 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | Console 到 Central-Agent 的通信地址 |
| `LOG_LEVEL` | `INFO` | 日志级别（DEBUG/INFO/WARNING/ERROR） |
| `DEMO_SAMPLES_DIR` | `/app/demo-samples` | 演示样本目录（容器内路径） |

Console 作为统一入口，其环境变量主要控制下游服务的路由。在单机部署场景下使用默认值即可；在多机部署场景下需将 `EDGE_AGENT_URL` 与 `CENTRAL_AGENT_URL` 指向实际服务地址。

### Edge-Agent 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `SVM_SERVICE_URL` | `http://svm-filter-service:8001` | SVM 初筛服务地址 |
| `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` | 共享分类模型服务地址 |
| `CLASSIFICATION_MODEL_NAME` | `qwen3.5-0.8b` | 模型标识符 |
| `CLASSIFICATION_API_KEY` | 空 | 模型服务鉴权密钥（可选） |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | `30` | 分类调用超时（秒） |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 中心上报地址 |
| `CENTRAL_AGENT_TIMEOUT_SECONDS` | `5` | 上报超时（秒） |
| `EDGE_ID` | `edge1` | 边缘节点标识 |
| `MAX_TIME_WINDOW` | `60` | 时间窗截断（秒） |
| `MAX_PACKET_COUNT` | `10` | 包数量截断 |
| `MAX_TOKEN_LENGTH` | `690` | Token 长度上限 |
| `EVIDENCE_CACHE_TTL_SECONDS` | `900` | 证据缓存 TTL（秒） |
| `LOG_LEVEL` | `INFO` | 日志级别 |

Edge-Agent 的环境变量控制检测链路的关键参数。`MAX_TIME_WINDOW`、`MAX_PACKET_COUNT`、`MAX_TOKEN_LENGTH` 三个参数定义了五阶段检测工作流中的双重截断机制，确保边缘侧资源消耗可控。`CENTRAL_AGENT_URL` 为空时 Edge-Agent 将跳过自动上报，但本地检测闭环仍能正常完成。

### Central-Agent 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `CENTRAL_AGENT_DB_PATH` | `/app/data/central-agent.db` | SQLite 数据库路径（容器内） |
| `EDGE_CONTEXT_URL_MAP` | `{}` | Edge ID 到 URL 的 JSON 映射 |
| `EXTERNAL_LLM_BASE_URL` | 空 | 外部 LLM API 地址 |
| `EXTERNAL_LLM_API_KEY` | 空 | 外部 LLM API 密钥 |
| `EXTERNAL_LLM_MODEL` | `gpt-4o-mini` | 外部 LLM 模型标识 |
| `EXTERNAL_LLM_TIMEOUT_SECONDS` | `45` | 外部 LLM 超时（秒） |
| `LOG_LEVEL` | `INFO` | 日志级别 |

Central-Agent 当前使用外部 LLM API（如 OpenAI）进行案件研判。初学者若暂无外部 API 访问权限，可不配置 `EXTERNAL_LLM_*` 变量，此时 `external_llm_configured` 健康检查字段将返回 `false`，案件研判功能降级但基础归档功能仍可用。`EDGE_CONTEXT_URL_MAP` 用于多 Edge 协同场景，格式为 JSON 字符串：`{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002"}`。

Sources: [docker-compose.yml](docker-compose.yml#L67-L86), [docs/references/deployment.md](docs/references/deployment.md#L94-L173), [central-agent/.env.example](central-agent/.env.example#L1-L6)

## 部署模式选择

系统支持四种部署模式，初学者建议从模式 B 开始，逐步探索其他模式。每种模式对应不同的服务组合与配置需求。

### 模式 A：边缘闭环（不含 Central-Agent）

此模式仅启动边缘检测链路，适用于验证五阶段检测工作流，无需配置外部 LLM API。

```bash
docker compose up -d central-edge-model-service svm-filter-service edge-agent console
```

此模式下 Console 的中央分析、案件、纠错相关入口视为降级不可用，Edge-Agent 的 `CENTRAL_AGENT_URL` 可留空或保持默认但容忍上报失败。

### 模式 B：完整三层（当前开发默认）

此模式启动全部五个服务，是初学者的推荐模式。需在 `.env` 文件或环境变量中配置外部 LLM API：

```bash
# .env 文件内容
EXTERNAL_LLM_BASE_URL=https://api.openai.com/v1
EXTERNAL_LLM_API_KEY=sk-your-api-key
EXTERNAL_LLM_MODEL=gpt-4o-mini
```

启动命令：

```bash
docker compose up -d
```

### 模式 C：Phase 2 多 Edge 联调

此模式用于验证多边缘节点协同能力，额外启动 `edge-agent-edge2` 与 `edge-agent-edge3`：

```bash
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
docker compose --profile multi-edge up -d
```

此模式下 Central-Agent 必须能按 `edge_id` 回拉指定 Edge 的 context 与下发动作。

### 模式 D：目标形态（Central 本地 LLM）

此模式为最终部署目标，Central-Agent 本地加载 LLM 模型而非调用外部 API。当前版本仍使用外部 API，此模式作为后续演进方向。

| 模式 | 服务数量 | GPU 需求 | 外部 API | 适用场景 |
|------|---------|---------|---------|---------|
| A | 4 个 | 1 个 | 不需要 | 边缘检测验证 |
| B | 5 个 | 1 个 | 需要 | 完整功能体验 |
| C | 7 个 | 1 个 | 需要 | 多 Edge 协同验证 |
| D | 5 个 | 2 个 | 不需要 | 生产部署（规划中） |

Sources: [docs/references/deployment.md](docs/references/deployment.md#L175-L248), [docker-compose.yml](docker-compose.yml#L130-L212)

## 演示样本与验证流程

系统内置三个演示样本，放置于 `data/test_traffic/demo_show/` 目录，并在 Console 容器构建时复制至 `/app/demo-samples/`。初学者可通过 Web UI 上传这些样本验证检测流程。

| 文件名 | 场景描述 | 预期检测行为 |
|--------|---------|-------------|
| DC-2_ai攻击.pcapng | AI 攻击流量 | 触发威胁告警 |
| DC-2_靶机.pcapng | 靶机实验流量 | 检测实验行为 |
| 永恒之蓝.pcapng | 永恒之蓝漏洞利用 | 高危威胁识别 |

**验证步骤**：

1. 浏览器访问 `http://localhost:3000`
2. 点击"上传 Pcap 文件"或选择演示样本
3. 观察五阶段检测进度（流重组 → 双重截断 → SVM 初筛 → 跨模态分词 → LLM 推理）
4. 查看检测结果与威胁叙事
5. 验证 Central-Agent 是否成功接收结构化情报（需配置外部 LLM API）

Sources: [console/Dockerfile](console/Dockerfile#L52-L55), [README.md](README.md#L99-L112)

## 常见启动问题排查

初学者在启动过程中可能遇到以下问题，本节提供系统化的排查路径。

### 问题 1：容器启动失败

**现象**：`docker compose ps` 显示某服务状态为 `Exit 1` 或 `Restarting`

**排查步骤**：

```bash
# 查看容器日志
docker logs tanwei-central-edge-model-service
docker logs tanwei-edge-agent
docker logs tanwei-svm-filter

# 检查资源限制
docker stats --no-stream

# 验证网络连通性
docker network inspect anxun_tanwei-internal
```

**常见原因**：
- GPU 环境未配置：参考"前置条件与硬件要求"节安装 NVIDIA Container Toolkit
- 内存不足：调整 `docker-compose.yml` 中的 `memory` 限制或增加宿主机内存
- 端口冲突：检查 3000/8001/8002/8003/8090 端口是否被占用

### 问题 2：健康检查超时

**现象**：`docker compose ps` 显示服务状态为 `health: starting` 长时间不变

**排查步骤**：

```bash
# 手动执行健康检查命令
docker exec tanwei-central-edge-model-service curl -f http://localhost:8090/health

# 检查 vLLM 启动日志
docker logs tanwei-central-edge-model-service 2>&1 | grep -i vllm
```

**常见原因**：
- 模型加载耗时过长：vLLM 首次加载模型需 1-3 分钟，耐心等待
- GPU 显存不足：降低 `VLLM_GPU_MEMORY_UTILIZATION` 至 0.6 或 0.5
- 模型文件损坏：重新下载 Qwen3.5-0.8B 权重

### 问题 3：服务间通信失败

**现象**：Edge-Agent 日志显示连接 SVM 或 Model Service 失败

**排查步骤**：

```bash
# 进入容器测试网络
docker exec -it tanwei-edge-agent bash
curl http://svm-filter-service:8001/health
curl http://central-edge-model-service:8090/health
```

**常见原因**：
- 服务未启动：确认所有依赖服务已通过健康检查
- 网络配置错误：检查 `docker-compose.yml` 中的 `networks` 配置
- 环境变量错误：验证 `SVM_SERVICE_URL` 与 `CLASSIFICATION_MODEL_BASE_URL` 配置

Sources: [docs/比赛文档/GPU运行环境与启动排障说明.md](docs/比赛文档/GPU运行环境与启动排障说明.md#L83-L115)

## 后续学习路径

完成快速启动后，初学者可按以下路径深入理解系统：

- **体验检测流程**：阅读 [演示样本与检测流程体验](3-yan-shi-yang-ben-yu-jian-ce-liu-cheng-ti-yan)，通过实际操作理解五阶段检测工作流
- **理解架构设计**：阅读 [三层架构拓扑与职责边界](6-san-ceng-jia-gou-tuo-bu-yu-zhi-ze-bian-jie)，掌握 Console-Edge-Central 的职责划分
- **配置多节点部署**：阅读 [多 Edge 协同模式部署](4-duo-edge-xie-tong-mo-shi-bu-shu)，学习多边缘节点环境配置
- **深入环境变量**：阅读 [环境变量配置详解](5-huan-jing-bian-liang-pei-zhi-xiang-jie)，了解生产环境参数调优

系统架构的核心是**端云协同**：Edge-Agent 在边缘侧完成检测闭环，仅向 Central-Agent 上报结构化情报（不上传原始 pcap/payload），Central-Agent 负责案件编排与全网研判。这种设计在保证检测精度的同时，实现了核心网上行带宽压降超过 70% 的目标。初学者应首先理解这一核心价值，再逐步深入各模块的技术细节。