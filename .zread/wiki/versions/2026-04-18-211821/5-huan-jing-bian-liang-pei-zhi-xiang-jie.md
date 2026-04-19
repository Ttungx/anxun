探微系统的环境变量架构遵循**服务隔离、职责明确**的设计原则，将五层微服务架构的配置参数进行系统性分解。每个服务通过独立的环境变量集控制其行为边界，支持从单边缘节点开发调试到多边缘协同生产的平滑过渡。本页面梳理全栈环境变量的语义定义、默认值策略、依赖关系与配置最佳实践，帮助中级开发者理解配置驱动的服务编排逻辑。

Sources: [docker-compose.yml](docker-compose.yml#L1-L328), [docs/references/deployment.md](docs/references/deployment.md#L1-L248)

## 服务拓扑与配置分层

探微采用**五容器微服务架构**，环境变量按照服务职责分为六个配置域：

```mermaid
graph TD
    A[Console 统一控制台<br/>环境变量层] --> B[Central Agent<br/>中心研判配置]
    A --> C[Edge Agent<br/>边缘检测配置]
    C --> D[SVM Filter Service<br/>初筛服务配置]
    C --> E[Central Edge Model Service<br/>共享模型服务配置]
    
    B -->|EDGE_CONTEXT_URL_MAP| C
    C -->|CENTRAL_AGENT_URL| B
    A -->|EDGE_AGENT_URL| C
    A -->|CENTRAL_AGENT_URL| B
    
    style A fill:#e1f5ff
    style B fill:#fff4e1
    style C fill:#f0f9ff
    style D fill:#faf5ff
    style E fill:#f5f5f5
```

**配置层间的关键依赖关系**：Console 通过 `EDGE_AGENT_URL` 和 `CENTRAL_AGENT_URL` 连接边缘检测与中心研判两条数据通路；Edge Agent 通过 `CENTRAL_AGENT_URL` 上报结构化事件包，Central Agent 通过 `EDGE_CONTEXT_URL_MAP` 回拉边缘侧证据上下文，形成双向通信闭环。各服务支持**配置降级策略**——当依赖服务不可达时，通过空值或默认值实现本地闭环运行，避免配置缺失导致服务启动失败。

Sources: [docker-compose.yml](docker-compose.yml#L157-L328), [console/backend/app/main.py](console/backend/app/main.py#L54-L76)

## Console 控制台配置

Console 作为统一管理入口，承载边缘检测触发、中心研判代理与演示样本托管三重职责。其环境变量控制**边缘路由映射**与**样本路径定位**。

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `EDGE_AGENT_URL` | `http://edge-agent:8002` | String | 默认边缘检测入口，用于单 Edge 模式下的检测请求路由 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | String | 中心研判服务地址，用于案件查询、复核与全网分析代理 |
| `EDGE_URL_MAP` | 空 | String | 多边缘节点 URL 映射，格式：`edge1=http://edge-agent:8002,edge2=http://edge-agent-edge2:8002` |
| `LOG_LEVEL` | `INFO` | Enum | 日志级别：`DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `DEMO_SAMPLES_DIR` | `/app/demo-samples` | Path | 演示样本存储目录，用于控制台内置的样本展示 |

**多边缘路由策略**：`EDGE_URL_MAP` 使用逗号分隔的键值对语法，Console 后端在启动时解析为 `Dict[str, str]` 结构。若未配置，系统回退到 `EDGE_AGENT_URL` 单节点模式。配置示例：

```bash
EDGE_URL_MAP=edge1=http://edge-agent:8002,edge2=http://edge-agent-edge2:8002,edge3=http://edge-agent-edge3:8002
```

**样本路径解析优先级**：当 `DEMO_SAMPLES_DIR` 未显式配置时，Console 会按优先级自动探测：容器内标准路径 `/app/demo-samples` → 本地开发路径 `data/test_traffic/demo_show` → 回退到 `/app/demo-samples`。这种**环境自适应策略**简化了开发环境与生产环境的配置切换。

Sources: [console/Dockerfile](console/Dockerfile#L60-L67), [console/backend/app/main.py](console/backend/app/main.py#L43-L76)

## Edge Agent 边缘检测配置

Edge Agent 是五阶段检测工作流的执行引擎，环境变量覆盖**服务发现、流重组参数、模型调用、证据缓存与中心上报**五大配置域。

### 服务发现与通信

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `SVM_SERVICE_URL` | `http://svm-filter-service:8001` | String | SVM 初筛服务地址，第一阶段流量过滤器入口 |
| `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` | String | 共享分类模型服务地址，LLM 推理入口 |
| `CLASSIFICATION_MODEL_NAME` | `qwen3.5-0.8b` | String | 基础模型标识，当前版本为 Qwen3.5-0.8B |
| `CLASSIFICATION_API_KEY` | 空 | String | 共享模型服务鉴权令牌（可选） |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | `30` | Float | 分类请求超时阈值，超过则判定推理失败 |
| `CLASSIFICATION_ADAPTER_NAME` | 空 | String | LoRA adapter 名称（预留位，v1 默认不启用） |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | String | 中心研判上报地址，留空则跳过自动上报 |
| `CENTRAL_AGENT_TIMEOUT_SECONDS` | `5` | Float | 中心上报超时阈值，超时后记录告警日志但不阻断本地检测 |

**服务发现降级策略**：Edge Agent 在启动时不强制校验依赖服务可达性，允许在 `CENTRAL_AGENT_URL` 为空或不可达时以**边缘闭环模式**运行。这种设计遵循**边缘优先原则**——即使中心侧服务宕机，边缘侧仍能完成本地检测并返回结果，仅缺失中心研判的跨区域关联能力。

### 流重组与检测参数

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `MAX_TIME_WINDOW` | `60` | Int | 流重组时间窗上限（秒），超过该时间窗的包不再参与重组 |
| `MAX_PACKET_COUNT` | `10` | Int | 单流最大包数截断阈值，防止长流消耗过多内存 |
| `MAX_TOKEN_LENGTH` | `690` | Int | Token 序列最大长度，用于 LLM 输入截断 |
| `UPLOAD_DIR` | `/app/uploads` | Path | 上传文件临时存储目录 |
| `EDGE_ID` | `edge1` | String | 边缘节点唯一标识符，用于多 Edge 场景下的报告溯源 |
| `EVIDENCE_CACHE_TTL_SECONDS` | `900` | Int | 证据缓存有效期（秒），超时后清理本地证据索引 |

**流重组参数的调优建议**：`MAX_TIME_WINDOW` 与 `MAX_PACKET_COUNT` 共同构成**双重截断机制**，平衡检测精度与资源消耗。在校园网场景下，`60秒/10包` 的默认配置能够覆盖典型短流与中等长度流；针对高吞吐数据中心场景，建议将 `MAX_PACKET_COUNT` 提升至 `20` 以捕获长流攻击模式，同时监控内存占用。

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L89-L110), [docker-compose.yml](docker-compose.yml#L84-L124)

### 日志配置

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `LOG_LEVEL` | `INFO` | Enum | 日志级别 |
| `LOG_FORMAT` | `console` | Enum | 日志格式：`console`（彩色可读）、`json`（结构化日志） |
| `LOG_FILE` | 空 | Path | 日志文件路径，启用后同时输出到文件与标准输出 |

**生产环境日志建议**：启用 `LOG_FORMAT=json` 配合日志聚合平台（如 ELK、Loki）实现跨服务日志关联分析；开发环境保持 `console` 格式便于终端调试。日志文件自动支持轮转（10MB）、压缩（gzip）与保留策略（7天）。

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L38-L76)

## Central Edge Model Service 共享模型配置

Central Edge Model Service 作为**多边缘共享的推理服务入口**，承载 vLLM 推理引擎的配置与生命周期管理。环境变量控制**模型路径、GPU 资源分配、Adapter 开关**三个核心维度。

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `MODEL_PATH` | `/models/qwen3.5-0.8b` | Path | 模型权重文件路径，映射到宿主机 `./model` 目录 |
| `MODEL_NAME` | `qwen3.5-0.8b` | String | 模型标识符，用于 API 响应的 `model` 字段 |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.8` | Float | vLLM GPU 显存占用比例，范围 [0,1] |
| `ENABLE_ADAPTERS` | `false` | Bool | 是否启用 LoRA adapter 动态加载 |
| `DEFAULT_ADAPTER` | 空 | String | 默认启用的 adapter 名称（需 `ENABLE_ADAPTERS=true`） |
| `HOST` | `0.0.0.0` | String | 服务监听地址 |
| `PORT` | `8090` | Int | 服务监听端口 |
| `UPSTREAM_TIMEOUT_SECONDS` | `60` | Float | 上游 vLLM 引擎请求超时阈值 |

**GPU 显存调优策略**：`VLLM_GPU_MEMORY_UTILIZATION=0.8` 为 Qwen3.5-0.8B 在 8GB GPU 上的保守配置，预留 20% 显存用于 KV cache 动态扩展。若部署更大模型（如 Qwen3.5-7B），建议降低至 `0.6` 或扩充 GPU 显存至 16GB 以上。

**Adapter 预留机制**：`ENABLE_ADAPTERS` 与 `DEFAULT_ADAPTER` 为后续模型微调场景预留配置入口，当前版本保持关闭状态。启用后支持动态加载 LoRA adapter 实现领域适配，无需重新部署基础模型。

Sources: [central-edge-model-service/Dockerfile](central-edge-model-service/Dockerfile#L30-L37), [central-edge-model-service/app/config.py](central-edge-model-service/app/config.py#L1-L25), [docker-compose.yml](docker-compose.yml#L27-L34)

## SVM Filter Service 初筛服务配置

SVM Filter Service 作为**第一级漏斗**，在微秒级延迟下过滤 99% 高置信度正常流量。环境变量控制模型加载路径与日志输出。

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `SVM_MODEL_PATH` | `/app/models/svm_model.pkl` | Path | SVM 模型文件路径 |
| `LOG_LEVEL` | `INFO` | Enum | 日志级别 |
| `LOG_FORMAT` | `console` | Enum | 日志格式：`console` 或 `json` |

**模型加载策略**：服务启动时优先从 `SVM_MODEL_PATH` 加载预训练模型，若文件不存在则自动训练一个**默认演示模型**（基于合成数据）。生产环境应通过 volume 映射将训练好的模型注入容器，避免启动时的临时训练延迟。

Sources: [svm-filter-service/Dockerfile](svm-filter-service/Dockerfile#L33-L35), [svm-filter-service/app/main.py](svm-filter-service/app/main.py#L38-L55)

## Central Agent 中心研判配置

Central Agent 负责跨边缘报告归档、案件编排与综合研判，环境变量覆盖**数据持久化、外部 LLM 调用、边缘回拉通道**三大配置域。

### 数据持久化与核心配置

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `CENTRAL_AGENT_DB_PATH` | `/app/data/central-agent.db` | Path | SQLite 数据库文件路径，存储 reports、cases、corrections 表 |
| `LOG_LEVEL` | `INFO` | Enum | 日志级别 |

### 外部 LLM 研判配置

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `EXTERNAL_LLM_BASE_URL` | 空 | String | 外部 LLM API Base URL（如 OpenAI 兼容端点） |
| `EXTERNAL_LLM_API_KEY` | 空 | String | 外部 LLM API Key |
| `EXTERNAL_LLM_MODEL` | `gpt-4o-mini` | String | 外部 LLM 模型标识 |
| `EXTERNAL_LLM_TIMEOUT_SECONDS` | `45` | Float | 外部 LLM 请求超时阈值 |

**当前开发策略**：Central Agent 通过 `EXTERNAL_LLM_*` 变量调用外部 API 实现综合研判，这是**算力受限下的开发替代方案**。生产环境应迁移至本地 LLM（如 Qwen3.5-14B），通过私有化部署保障数据隐私与推理延迟可控性。

Sources: [central-agent/app/main.py](central-agent/app/main.py#L38-L43), [central-agent/app/llm_client.py](central-agent/app/llm_client.py#L12-L18), [docker-compose.yml](docker-compose.yml#L234-L241)

### 边缘回拉通道配置

| 变量名 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `EDGE_CONTEXT_URL_MAP` | `{}` | JSON String | `edge_id -> base_url` 映射，用于 Central 到 Edge 的证据回拉 |
| `EDGE_CLIENT_TIMEOUT_SECONDS` | `10` | Float | Central-to-Edge context retrieval 超时阈值 |

**多边缘关联的必填配置**：在多 Edge 协同模式下，`EDGE_CONTEXT_URL_MAP` 是 Central Agent 实现**跨边缘证据补全**的关键配置。若未配置，Central 在 `request_more_context` 阶段将无法向指定 Edge 发起回拉请求，导致研判闭环失败。配置示例：

```bash
EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
```

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L15-L26), [docker-compose.yml](docker-compose.yml#L235)

## 部署模式与配置策略

探微支持三种渐进式部署模式，每种模式对应不同的环境变量配置策略：

### 模式 A：边缘闭环模式

**适用场景**：边缘侧检测能力验证，无需中心研判。

**启动命令**：
```bash
docker compose up -d central-edge-model-service svm-filter-service edge-agent console
```

**配置要点**：
- `CENTRAL_AGENT_URL` 留空或保持默认（容忍上报失败告警）
- Console 的 `CENTRAL_AGENT_URL` 配置无效，中心研判相关接口降级不可用
- Edge Agent 完成本地检测闭环，返回 `meta.central_reporting=null`

Sources: [docs/references/deployment.md](docs/references/deployment.md#L126-L139)

### 模式 B：完整三层模式（当前开发默认）

**适用场景**：端到端联调，包含边缘检测与中心研判。

**启动命令**：
```bash
export EXTERNAL_LLM_BASE_URL="https://your-llm-endpoint.example/v1"
export EXTERNAL_LLM_API_KEY="your-api-key"
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002"}'
docker compose up -d
```

**配置要点**：
- 必须配置 `EXTERNAL_LLM_BASE_URL` 与 `EXTERNAL_LLM_API_KEY`，否则 Central 综合研判接口返回 503
- `EDGE_CONTEXT_URL_MAP` 至少包含 `edge1` 映射，支持中心回拉单边缘证据
- 所有服务通过 `tanwei-internal` 桥接网络互通

Sources: [docs/references/deployment.md](docs/references/deployment.md#L141-L160)

### 模式 C：多 Edge 协同模式

**适用场景**：跨区域威胁关联与全网研判验证。

**启动命令**：
```bash
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}'
docker compose --profile multi-edge up -d
```

**配置要点**：
- `EDGE_CONTEXT_URL_MAP` 必须包含所有 Edge 实例的 URL 映射
- 每个 Edge 实例通过 `EDGE_ID` 环境变量区分身份（`edge1`、`edge2`、`edge3`）
- Console 通过 `EDGE_URL_MAP` 支持多边缘路由与广播对比模式

Sources: [docs/references/deployment.md](docs/references/deployment.md#L162-L179), [docker-compose.yml](docker-compose.yml#L127-L195)

## 配置管理与安全建议

### 环境变量注入方式

**推荐方式**：使用 `.env` 文件统一管理敏感配置（如 API Key），通过 Docker Compose 的 `env_file` 指令注入：

```bash
# .env
EXTERNAL_LLM_API_KEY=sk-your-actual-key
CLASSIFICATION_API_KEY=optional-model-key
```

```yaml
# docker-compose.yml
central-agent:
  env_file:
    - .env
```

**安全红线**：
- `.env` 文件必须加入 `.gitignore`，禁止提交到版本控制
- 生产环境通过**密钥管理服务**（如 Vault、AWS Secrets Manager）动态注入敏感变量
- 避免在 Dockerfile 中硬编码密钥，`CLASSIFICATION_API_KEY` 与 `EXTERNAL_LLM_API_KEY` 默认值必须为空字符串

Sources: [docker-compose.yml](docker-compose.yml#L232-L233), [.gitignore](.gitignore#L1)

### 配置变更与重启策略

**容器级配置热更新**：修改 `docker-compose.yml` 中的环境变量后，需执行：

```bash
docker compose up -d --force-recreate <service-name>
```

**避免全量重启**：探微采用**服务降级设计**，单个服务的配置变更不应触发其他服务重启。例如，调整 `SVM_MODEL_PATH` 仅需重建 `svm-filter-service`，Edge Agent 通过服务发现机制自动重连。

### 配置验证与诊断

**启动健康检查**：所有服务在 Dockerfile 中配置了 `HEALTHCHECK` 指令，通过 HTTP 端点验证配置有效性：

```bash
# 快速验证所有服务配置
curl -s http://localhost:3000/health    # Console
curl -s http://localhost:8002/health    # Edge Agent
curl -s http://localhost:8001/health    # SVM Filter
curl -s http://localhost:8090/health     # Model Service
curl -s http://localhost:8003/health    # Central Agent
```

**常见配置错误**：

| 错误现象 | 诊断方向 | 解决方案 |
|----------|----------|----------|
| Edge Agent 上报超时 | `CENTRAL_AGENT_URL` 不可达 | 检查网络连通性或切换至边缘闭环模式 |
| Central 研判返回 503 | `EXTERNAL_LLM_*` 未配置 | 配置 `.env` 文件并重建 `central-agent` |
| 多 Edge 关联失败 | `EDGE_CONTEXT_URL_MAP` 缺失映射项 | 补全所有 Edge 的 URL 映射 |
| SVM 模型加载失败 | `SVM_MODEL_PATH` 路径错误 | 检查 volume 映射或使用默认模型 |

Sources: [docs/比赛文档/GPU运行环境与启动排障说明.md](docs/比赛文档/GPU运行环境与启动排障说明.md#L1-L10), [docs/references/deployment.md](docs/references/deployment.md#L202-L225)

## 配置参考速查表

以下表格汇总所有环境变量，按服务分类便于快速查阅：

### Console 控制台

| 变量 | 默认值 | 必填 | 说明 |
|------|--------|------|------|
| `EDGE_AGENT_URL` | `http://edge-agent:8002` | 否 | 默认边缘检测入口 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 否 | 中心研判地址 |
| `EDGE_URL_MAP` | 空 | 多 Edge 模式必填 | 多边缘 URL 映射 |
| `LOG_LEVEL` | `INFO` | 否 | 日志级别 |
| `DEMO_SAMPLES_DIR` | `/app/demo-samples` | 否 | 演示样本路径 |
| `EDGE_AGENT_POLL_MAX_ATTEMPTS` | `600` | 否 | Edge 结果轮询最大次数 |

### Edge Agent 边缘检测

| 变量 | 默认值 | 必填 | 说明 |
|------|--------|------|------|
| `SVM_SERVICE_URL` | `http://svm-filter-service:8001` | 否 | SVM 初筛服务 |
| `CLASSIFICATION_MODEL_BASE_URL` | `http://central-edge-model-service:8090` | 否 | 共享模型服务 |
| `CLASSIFICATION_MODEL_NAME` | `qwen3.5-0.8b` | 否 | 模型标识 |
| `CLASSIFICATION_API_KEY` | 空 | 否 | 模型服务鉴权 |
| `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | `30` | 否 | 分类超时 |
| `CLASSIFICATION_ADAPTER_NAME` | 空 | 否 | Adapter 名称 |
| `MAX_TIME_WINDOW` | `60` | 否 | 流重组时间窗 |
| `MAX_PACKET_COUNT` | `10` | 否 | 单流最大包数 |
| `MAX_TOKEN_LENGTH` | `690` | 否 | Token 长度上限 |
| `UPLOAD_DIR` | `/app/uploads` | 否 | 上传目录 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | 否 | 中心上报地址 |
| `CENTRAL_AGENT_TIMEOUT_SECONDS` | `5` | 否 | 上报超时 |
| `EDGE_ID` | `edge1` | 多 Edge 模式必填 | 边缘节点 ID |
| `EVIDENCE_CACHE_TTL_SECONDS` | `900` | 否 | 证据缓存 TTL |
| `LOG_LEVEL` | `INFO` | 否 | 日志级别 |
| `LOG_FORMAT` | `console` | 否 | 日志格式 |
| `LOG_FILE` | 空 | 否 | 日志文件路径 |

### Central Edge Model Service 共享模型

| 变量 | 默认值 | 必填 | 说明 |
|------|--------|------|------|
| `MODEL_PATH` | `/models/qwen3.5-0.8b` | 否 | 模型权重路径 |
| `MODEL_NAME` | `qwen3.5-0.8b` | 否 | 模型标识 |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.8` | 否 | GPU 显存占用比例 |
| `ENABLE_ADAPTERS` | `false` | 否 | 启用 Adapter |
| `DEFAULT_ADAPTER` | 空 | 否 | 默认 Adapter |
| `HOST` | `0.0.0.0` | 否 | 监听地址 |
| `PORT` | `8090` | 否 | 监听端口 |
| `UPSTREAM_TIMEOUT_SECONDS` | `60` | 否 | 上游超时 |

### SVM Filter Service 初筛服务

| 变量 | 默认值 | 必填 | 说明 |
|------|--------|------|------|
| `SVM_MODEL_PATH` | `/app/models/svm_model.pkl` | 否 | 模型文件路径 |
| `LOG_LEVEL` | `INFO` | 否 | 日志级别 |
| `LOG_FORMAT` | `console` | 否 | 日志格式 |

### Central Agent 中心研判

| 变量 | 默认值 | 必填 | 说明 |
|------|--------|------|------|
| `CENTRAL_AGENT_DB_PATH` | `/app/data/central-agent.db` | 否 | SQLite 数据库路径 |
| `EXTERNAL_LLM_BASE_URL` | 空 | 完整模式必填 | 外部 LLM URL |
| `EXTERNAL_LLM_API_KEY` | 空 | 完整模式必填 | 外部 LLM Key |
| `EXTERNAL_LLM_MODEL` | `gpt-4o-mini` | 否 | LLM 模型标识 |
| `EXTERNAL_LLM_TIMEOUT_SECONDS` | `45` | 否 | LLM 超时 |
| `EDGE_CONTEXT_URL_MAP` | `{}` | 多 Edge 模式必填 | Edge URL 映射 |
| `EDGE_CLIENT_TIMEOUT_SECONDS` | `10` | 否 | 边缘回拉超时 |
| `LOG_LEVEL` | `INFO` | 否 | 日志级别 |

**下一步阅读建议**：理解环境变量配置后，建议深入阅读 [系统架构与部署说明](6-xi-tong-jia-gou-tuo-bu-yu-zhi-ze-bian-jie) 了解服务通信边界，或前往 [多 Edge 协同模式部署](4-duo-edge-xie-tong-mo-shi-bu-shu) 实践多边缘节点的环境变量编排。