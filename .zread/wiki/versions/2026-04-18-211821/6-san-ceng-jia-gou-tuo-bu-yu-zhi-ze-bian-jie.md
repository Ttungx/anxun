探微系统采用**三层分离架构**设计，通过清晰的职责边界与通信约束实现端云协同智能分析。该架构将系统划分为控制平面、边缘执行平面、中心认知平面三个独立层级，各层通过结构化契约进行数据交换，确保隐私保护与带宽优化的同时，维持端云协作的实时性与准确性。

Sources: [architecture.md](docs/design-docs/architecture.md#L1-L73)

## 架构全景与拓扑结构

三层架构通过严格的单向依赖与数据流向控制，形成漏斗型信息聚合模式：边缘层产生结构化事件摘要，中心层进行跨节点关联与案件编排，控制台层提供统一管理与可视化入口。所有层级间通信遵循白名单机制，原始流量数据（pcap、payload、hex dump）严禁跨层传输，确保隐私数据不出边缘域。

```mermaid
graph TB
    subgraph "控制平面 Control Plane"
        Console[Console 统一控制台<br/>管理员入口与可视化]
    end

    subgraph "边缘执行平面 Edge Execution Plane"
        EdgeAgent[Edge Agent 边缘智能体<br/>五阶段检测工作流]
        SVMFilter[SVM Filter Service<br/>轻量级流量初筛]
        EvidenceCache[Evidence Cache<br/>短期证据缓存]
    end

    subgraph "中心认知平面 Central Cognitive Plane"
        CentralAgent[Central Agent 中心智能体<br/>案件编排与复核闭环]
        CentralDB[(Central Database<br/>案件与纠错记录)]
    end

    subgraph "共享模型服务 Shared Model Service"
        ModelService[Central-Edge Model Service<br/>共享分类模型推理]
        vLLM[vLLM 推理引擎<br/>GPU 加速]
    end

    Console -->|检测任务提交| EdgeAgent
    Console -->|案件查询与复核| CentralAgent
    Console -->|全网研判触发| CentralAgent
    
    EdgeAgent -->|流量初筛| SVMFilter
    EdgeAgent -->|分类推理| ModelService
    EdgeAgent -->|Event Package 上报| CentralAgent
    
    CentralAgent -->|Context Retrieval| EdgeAgent
    CentralAgent -->|Action Dispatch| EdgeAgent
    CentralAgent -->|案件持久化| CentralDB
    
    ModelService -->|OpenAI-Compatible API| vLLM

    style Console fill:#e1f5ff
    style EdgeAgent fill:#fff4e1
    style CentralAgent fill:#f0f0ff
    style ModelService fill:#e8f5e9
```

Sources: [docker-compose.yml](docker-compose.yml#L1-L200)

## 第一层：控制平面

控制平面以 **Console** 为核心，承担管理员统一入口与全局视图职责。该层不参与实际流量检测流程，仅负责协调边缘节点任务分发、中心案件查询以及全网威胁态势展示。控制台通过代理模式与边缘智能体、中心智能体通信，避免直接访问底层模型服务，保持架构治理边界的完整性。

Sources: [main.py](console/backend/app/main.py#L1-L200)

### 职责边界与所有权

控制平面拥有以下核心职责：**统一管理员入口**、**多 Edge 状态与报告浏览**、**单 Edge 分析触发**、**案件复核与全网综合研判**。该层不拥有流量检测实现、边缘分类推理逻辑以及中心推理模型内部细节，确保职责清晰、耦合度低。

| 职责类别 | 拥有 | 不拥有 |
|---------|------|--------|
| 流量处理 | ❌ | ✅ 边缘侧完成 |
| 特征工程 | ❌ | ✅ 边缘侧维护 |
| 分类推理 | ❌ | ✅ 模型服务执行 |
| 任务调度 | ✅ 边缘节点路由 | ❌ 检测逻辑 |
| 案件管理 | ✅ 查询与触发 | ❌ 编排逻辑 |

Sources: [architecture.md](docs/design-docs/architecture.md#L29-L48)

### 边缘路由与广播机制

控制台后端实现智能边缘路由策略，支持单 Edge 检测与多 Edge 广播模式。`resolve_edge_targets` 函数根据 `edge_id` 与广播配置，动态解析目标边缘节点 URL 映射，实现任务分发策略的灵活配置。

```python
# 边缘路由解析逻辑
targets = resolve_edge_targets(
    selected_edge_id=edge_id,
    broadcast_enabled=broadcast_enabled,
    broadcast_edge_ids=broadcast_edge_ids,
    edge_url_map=EDGE_URL_MAP,
)
```

Sources: [edge_routing.py](console/backend/app/edge_routing.py#L1-L43)

## 第二层：边缘执行平面

边缘执行平面以 **Edge Agent** 为核心，承担本地流量分析闭环、证据缓存、以及端云契约生成职责。该层执行完整的五阶段检测工作流（流重组 → SVM 初筛 → LLM 分类 → 事件聚合 → 报告映射），通过证据缓存机制支持中心按需回拉上下文，避免全量原始数据上云。

Sources: [main.py](edge-agent/app/main.py#L1-L200)

### 五阶段检测工作流

边缘智能体执行 `sense → assess → cache → act` 循环，每个阶段有明确的输入输出边界：

1. **Sense 阶段**：接收 pcap 文件，执行五元组重组与双重截断，生成流级元数据
2. **Ass 阶段**：调用 SVM 初筛过滤 99% 正常流量，LLM 分类推理生成标签与置信度
3. **Cache 阶段**：写入 `(event_id, evidence_id)` 级别的短期证据缓存（默认 TTL=900s）
4. **Act 阶段**：响应中心取证请求与观察动作下发，不阻塞主检测链

Sources: [architecture.md](docs/design-docs/architecture.md#L74-L101)

### 证据缓存与 Retrieval Handle

边缘层维护证据缓存，支持四级检索粒度（summary_plus、evidence_plus、correlated_flows、raw_window），通过 `retrieval_handle` 向中心层暴露取证能力。缓存机制确保原始流量数据（pcap、payload）仅存于边缘侧，中心层仅能通过结构化契约访问摘要与证据信号。

| 检索级别 | 包含内容 | 数据敏感性 |
|---------|---------|-----------|
| summary_plus | 事件摘要、标签、置信度 | 低 |
| evidence_plus | summary + 轻量级证据 | 中 |
| correlated_flows | evidence + 关联流元数据 | 中高 |
| raw_window | 完整原始窗口数据 | 高（受保护） |

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81)

### 端云契约：Event Package 结构

边缘层向中心层上报的主契约为 **EventPackageIn**，顶层字段包括 `edge_id`、`event_id`、`flow_id`、`session_id`、`source`、`reported_at` 以及嵌套的 `event` 结构体。`event` 真实字段包括：

- **identity**：事件唯一标识（event_id、edge_id、flow_id、session_id）
- **flow_summary**：五元组、包数、字节数等流级摘要
- **edge_assessment**：边缘标签、置信度、SVM 分数、LLM 标签
- **lightweight_evidence**：IOC、可疑实体、特征信号
- **local_context**：本地上下文信息
- **retrieval_handle**：证据回拉句柄（evidence_id、available_levels、cache_ttl_seconds）

Sources: [architecture.md](docs/design-docs/architecture.md#L150-L200)

Sources: [models.py](central-agent/app/models.py#L85-L152)

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L92-L200)

## 第三层：中心认知平面

中心认知平面以 **Central Agent** 为核心，承担跨 Edge 关联分析、案件编排、复核纠错、以及动作下发职责。该层执行 `ingest → triage → investigation → resolution` 循环，通过结构化情报归档与纠错记录维护全局威胁知识库，不直接处理原始流量数据。

Sources: [main.py](central-agent/app/main.py#L1-L200)

### 案件编排与复核闭环

中心智能体接收边缘层上报的 Event Package，执行自动去重、案件挂载、跨 Edge 关联信号分析。复核循环（Review Loop）根据边缘标签置信度决定是否请求更多上下文，通过 LLM 二次分析确认或纠正边缘标签，生成纠错记录并写入持久化存储。

```python
# 复核循环核心逻辑
if decision == "confirm":
    # 边缘标签正确，直接结案
    store.resolve_case(case_id, final_label=edge_label, ...)
elif decision == "correct":
    # 边缘标签错误，写入纠错记录
    store.insert_correction(build_correction_record(case, primary_event, analysis))
```

Sources: [review_loop.py](central-agent/app/review_loop.py#L56-L200)

### 跨 Edge 关联信号分析

中心层维护 `correlation_summary` 结构，记录跨 Edge 共享的 identity 与 IOC 信号。该结构必须包含 `cross_edge_signals`（信号列表）、`cross_edge_signal_count`（信号数量）、`time_window`（首末事件时间窗），确保全网威胁态势的可追溯性与可解释性。

| 关联字段 | 数据类型 | 语义说明 |
|---------|---------|---------|
| cross_edge_signals | List[Signal] | 跨 Edge 共享的 IOC 与 identity |
| cross_edge_signal_count | int | 跨 Edge 信号总数 |
| time_window | dict | 案件首末事件时间窗 |
| correlated_edge_ids | List[str] | 涉及的 Edge ID 列表 |

Sources: [architecture.md](docs/design-docs/architecture.md#L102-L130)

### 动作下发机制

中心层通过 `EdgeClient` 向边缘层下发两类动作：**increase_observation**（增强观察）与 **track_entity**（实体跟踪）。动作下发需满足条件：高置信度威胁（confidence ≥ 0.9）且边缘层支持后续跟踪（`supports_followup_tracking = true`）。所有动作均通过结构化 API 传递，避免直接操作边缘侧数据。

Sources: [edge_client.py](central-agent/app/edge_client.py#L1-L200)

Sources: [review_loop.py](central-agent/app/review_loop.py#L181-L200)

## 服务通信白名单与边界约束

三层架构通过严格的通信白名单确保治理边界清晰。**允许的调用链**包括：Console → Edge Agent（检测任务提交）、Edge Agent → SVM Filter Service（流量初筛）、Edge Agent → Central-Edge Model Service（分类推理）、Edge Agent → Central Agent（事件上报）、Central Agent → Edge Agent（上下文回拉与动作下发）、Console → Central Agent（案件查询与复核）。

Sources: [architecture.md](docs/design-docs/architecture.md#L131-L166)

### 禁止的调用模式

以下调用链与数据传输被严格禁止：

| 调用链/数据 | 状态 | 原因 |
|-----------|------|------|
| Console → SVM Filter Service | ❌ | 绕过边缘治理边界 |
| Console → Central-Edge Model Service | ❌ | 绕过边缘治理边界 |
| Central Agent ← raw pcap/payload | ❌ | 隐私与带宽红线 |
| Central Agent 自动触发全网分析 | ❌ | 当前阶段要求手动触发 |
| Central Agent 直接接管 Edge 主检测链 | ❌ | 保持边缘实时性与隔离性 |

Sources: [architecture.md](docs/design-docs/architecture.md#L152-L166)

### 数据安全红线

中心层通过 `validate_structured_intel` 函数递归校验所有上报字段，拒绝包含以下关键词的字段：`pcap`、`payload`、`flowtext`、`packetbytes`、`rawpackets` 等原始数据标识。该红线确保结构化情报契约不含原始流量字节，从架构层面防止隐私泄露。

```python
DENIED_INTEL_FIELDS = {
    "pcap", "payload", "payloadbase64", "payloadhex",
    "flowtext", "packetbytes", "rawpackets", ...
}

def validate_structured_intel(value, path="root"):
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = normalize_field_name(key)
            if normalized in DENIED_INTEL_FIELDS:
                raise ValueError(f"Field `{path}.{key}` is not allowed.")
            validate_structured_intel(nested, f"{path}.{key}")
```

Sources: [security.py](central-agent/app/security.py#L1-L54)

## 共享模型服务架构

**Central-Edge Model Service** 作为独立服务层，为所有边缘节点提供共享的 LLM 分类推理入口。该服务暴露 OpenAI-compatible `/v1/chat/completions` 端点，底层对接 vLLM 推理引擎，支持 GPU 加速与多 adapter 接入预留。边缘层通过环境变量配置模型服务地址与超时时间，实现模型服务的统一管理与版本控制。

Sources: [main.py](central-edge-model-service/app/main.py#L1-L81)

### GPU 资源约束与部署拓扑

模型服务配置 GPU 资源预留（count: 1, capabilities: [gpu]），内存限制 4096M，CPU 限制 4 核。健康检查机制确保上游 vLLM 服务就绪后才接收推理请求，避免边缘侧超时错误。多边缘节点共享同一模型服务实例，通过 HTTP 负载均衡实现水平扩展。

Sources: [docker-compose.yml](docker-compose.yml#L8-L40)

## 容器编排与资源拓扑

系统采用五容器微服务架构，通过 Docker Compose 编排部署。**资源约束矩阵**如下：

| 服务 | 内存限制 | CPU 限制 | 特殊资源 |
|------|---------|---------|---------|
| central-edge-model-service | 4096M | 4 | GPU × 1 |
| svm-filter-service | 300M | - | - |
| edge-agent | 500M | - | - |
| central-agent | 500M | - | - |
| console-backend | 300M | - | - |

Sources: [docker-compose.yml](docker-compose.yml#L8-L180)

### 网络隔离与健康检查

所有服务部署于 `tanwei-internal` 内部网络，通过容器名进行服务发现。健康检查机制确保依赖服务就绪后才启动上层服务：模型服务健康检查（180s 启动期）→ 边缘智能体启动 → 中心智能体启动 → 控制台启动，形成依赖链式启动保护。

Sources: [docker-compose.yml](docker-compose.yml#L36-L200)

## 总结与架构设计原则

三层架构拓扑通过以下**核心设计原则**实现端云协同智能分析的可扩展性与隐私保护：

1. **职责单一原则**：每层仅拥有明确界定的职责，避免跨层实现逻辑
2. **数据最小化原则**：端云契约仅传递结构化摘要，原始流量数据留在边缘
3. **依赖白名单原则**：所有跨层调用必须显式声明，禁止绕过治理边界
4. **失败隔离原则**：边缘层本地闭环，中心层故障不影响边缘实时检测
5. **可观测性原则**：通过案件时间线、纠错记录、关联信号实现全局追溯

该架构确保系统在**高并发流量分析**、**跨节点威胁关联**、**隐私合规要求**三者之间达到平衡，为大规模部署与多租户场景提供坚实的架构基础。