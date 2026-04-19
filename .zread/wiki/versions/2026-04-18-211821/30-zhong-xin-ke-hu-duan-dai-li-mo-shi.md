中心客户端代理模式是 console 后端与 central-agent 之间的**适配器层架构模式**,承担 API 调用抽象、数据结构转换、服务降级保障三重职责。该模式通过 `CentralAgentClient` 类封装所有跨服务通信细节,为控制台前端提供稳定统一的控制面接口,同时实现 central-agent 不可用时的优雅降级策略。

## 架构定位与职责边界

在三层架构拓扑中,console 位于控制平面,通过中心客户端代理与 central-agent 中心认知平面交互。代理层位于 console backend 内部,作为控制面的专用适配器,将 central-agent 的复杂 API 契约转换为前端友好的数据结构,同时隔离跨服务调用的失败风险。

```mermaid
graph TB
    subgraph "控制平面"
        FE[Console Frontend]
        BE[Console Backend]
        CC[CentralAgentClient<br/>代理层]
    end
    
    subgraph "中心认知平面"
        CA[Central Agent API]
        STORAGE[(Case Storage)]
    end
    
    subgraph "边缘执行平面"
        EA[Edge Agents]
    end
    
    FE -->|用户操作| BE
    BE -->|委托调用| CC
    CC -->|HTTP 请求| CA
    CA -->|数据持久化| STORAGE
    CA -->|按需回拉| EA
    
    style CC fill:#4A90E2,stroke:#2E5C8A,stroke-width:3px
    style CA fill:#50C878,stroke:#2E7D4E
    style FE fill:#F5A623,stroke:#C17D10
```

**核心职责矩阵**:

| 职责维度 | 代理层职责 | 非职责边界 |
|---------|-----------|-----------|
| **API 抽象** | 封装 central-agent 的所有 HTTP 端点调用逻辑 | 不实现业务推理逻辑 |
| **数据转换** | 将 central-agent 归档格式转换为控制台视图格式 | 不修改原始检测结论 |
| **失败隔离** | 服务不可用时返回降级数据,避免前端崩溃 | 不替代 central-agent 的核心编排能力 |
| **超时控制** | 统一配置 HTTP 超时(普通请求 30s,分析请求 120s) | 不负责流量检测超时管理 |

Sources: [central_client.py](console/backend/app/central_client.py#L12-L20), [main.py](console/backend/app/main.py#L44-L46)

## API 代理表面与调用链路

`CentralAgentClient` 类暴露 9 个核心方法,覆盖边缘节点查询、报告检索、分析触发、案件管理、纠错记录五大场景。每个方法遵循**请求 → 转换 → 降级**的三段式处理流程,确保控制面始终可用。

**边缘节点查询链路**:

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant BE as Backend API
    participant CC as CentralAgentClient
    participant CA as Central Agent
    
    FE->>BE: GET /api/edges
    BE->>CC: list_edges()
    CC->>CA: GET /api/v1/edges
    CA-->>CC: 边缘节点清单
    
    alt central-agent 可用
        loop 每个节点
            CC->>CA: GET /api/v1/edges/{id}/reports/latest
            CA-->>CC: 最新报告
            CC->>CC: build_edge_latest_report()
        end
        CC-->>BE: 归一化边缘列表
    else central-agent 不可用
        CC->>CC: build_mock_edges()
        CC-->>BE: 模拟边缘数据
    end
    
    BE-->>FE: JSON 边缘清单
```

**方法列表与降级行为**:

| 方法 | 调用的 central-agent 端点 | 成功时行为 | 失败时降级策略 |
|------|--------------------------|-----------|---------------|
| `list_edges()` | `/api/v1/edges` + 遍历获取各节点最新报告 | 返回带状态、威胁计数的边缘清单 | 调用 `build_mock_edges()` 返回 2 个模拟节点 |
| `get_latest_report(edge_id)` | `/api/v1/edges/{id}/reports/latest` | 返回检测报告 + 摘要视图 | 调用 `build_mock_latest_report()` 返回模拟报告 |
| `list_edge_reports(edge_id)` | `/api/v1/edges/{id}/reports` | 返回历史报告列表 | 调用 `build_mock_report_history()` 返回 2 条模拟历史 |
| `analyze_edge(edge_id)` | `POST /api/v1/edges/{id}/analyze` | 触发单节点分析并返回更新报告 | 返回带 `triggered=True` 标记的模拟报告 |
| `analyze_network(edge_ids)` | `POST /api/v1/network/analyze` | 返回多节点关联分析结果 | 调用 `build_mock_network_analysis()` 返回模拟网络分析 |
| `list_cases()` | `/api/v1/cases` | 返回案件列表 | 返回空列表 `[]` |
| `get_case(case_id)` | `/api/v1/cases/{id}` | 返回案件详情 | 返回带 `unavailable` 状态的占位案件对象 |
| `trigger_case_review(case_id)` | `POST /api/v1/cases/{id}/review` | 触发复核并返回结果 | 返回带 `unavailable` 决策的模拟响应 |
| `list_corrections()` | `/api/v1/corrections` | 返回纠错记录列表 | 返回空列表 `[]` |

Sources: [central_client.py](console/backend/app/central_client.py#L22-L253), [main.py](console/backend/app/main.py#L569-L613)

## 数据转换与视图构建

代理层的核心价值在于**数据结构归一化**,将 central-agent 的归档格式转换为前端渲染所需的视图格式。转换逻辑分布在 `build_detection_result_from_archive()`、`build_edge_latest_report()` 等辅助函数中,处理字段映射、类型强制、默认值填充三类问题。

**归档格式 → 视图格式映射表**:

| 归档字段路径 | 视图字段路径 | 转换逻辑 |
|------------|-------------|---------|
| `report.threats[].evidence.flow_metadata` | `threats[].flow_metadata` | 提取流元数据,补充默认时间戳 |
| `threat.edge_classification.primary_label` | `threat.classification.primary_label` | 级联回退: `primary_label → category → title → "Unknown"` |
| `report.statistics.anomaly_flows_detected` | `statistics.anomaly_flows_detected` | 缺失时默认取 `threats` 数组长度 |
| `report.metrics.bandwidth_saved_percent` | `metrics.bandwidth_saved_percent` | 计算过滤率: `(normal_flows / total_flows) * 100` |
| `incidents[].rationale` | `incidents[].rationale` | 字符串强制,默认空字符串 |
| `edge_id` (字符串) | `display_name` | 格式化: `"edge_1" → "Edge 1"` |

**威胁对象转换示例**:

```python
# 归档格式 (来自 central-agent)
{
    "threat_id": "edge1-threat-001",
    "evidence": {
        "five_tuple": {"src_ip": "10.0.0.1", "dst_port": 443},
        "flow_metadata": {"packet_count": 128, "byte_count": 4096},
        "edge_classification": {"primary_label": "C2", "confidence": 0.92}
    },
    "svm_result": {"confidence": 0.88}
}

# 视图格式 (返回给前端)
{
    "id": "edge1-threat-001",
    "five_tuple": {"src_ip": "10.0.0.1", "dst_port": 443},
    "classification": {
        "primary_label": "C2",
        "secondary_label": "",
        "confidence": 0.92,  # 优先使用 edge_classification,回退到 svm_result
        "model": "central-agent-archive"
    },
    "flow_metadata": {
        "start_time": "2025-01-15T10:30:00Z",  # 缺失时使用报告时间戳
        "end_time": "2025-01-15T10:30:00Z",
        "packet_count": 128,
        "byte_count": 4096,
        "avg_packet_size": 32.0
    }
}
```

转换逻辑的关键原则是**防御性编程**:对每个可选字段执行类型检查、默认值填充、级联回退,确保即使 central-agent 返回不完整数据,代理层仍能构造出结构一致的视图对象。

Sources: [central_client.py](console/backend/app/central_client.py#L303-L423), [central_client.py](console/backend/app/central_client.py#L426-L453)

## 降级策略与模拟数据生成

当 central-agent 服务不可用时(HTTP 连接失败、超时、非 2xx 响应),代理层自动切换到降级模式,返回预定义的模拟数据。降级行为通过 `try-except` 块捕获 `httpx.HTTPError`,调用对应的 `build_mock_*()` 函数生成占位数据。

**降级触发条件矩阵**:

| 异常类型 | 触发场景 | 降级函数 | 数据特征 |
|---------|---------|---------|---------|
| `httpx.HTTPStatusError` | central-agent 返回 4xx/5xx 状态码 | `build_mock_edges()` | 2 个边缘节点,edge1 有 2 个威胁,risk_level=high |
| `httpx.ConnectError` | central-agent 未启动或网络隔离 | `build_mock_latest_report()` | 生成符合时间戳规范的单节点报告 |
| `httpx.TimeoutException` | 请求超过 30s(普通)或 120s(分析) | `build_mock_network_analysis()` | 2 节点网络分析,edge1 为最高风险节点 |
| `JSONDecodeError` | 响应体非合法 JSON | 对应字段的默认值填充 | 空列表、空字典或 "unknown" 字符串 |

**模拟数据一致性设计**:

```python
def build_mock_edges() -> List[Dict[str, Any]]:
    """生成 2 个边缘节点,edge1 高风险,edge2 低风险"""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return [
        {
            "edge_id": "edge1",
            "display_name": "Edge 1",
            "status": "online",
            "location": "Singapore Rack A",
            "last_reported_at": now.isoformat().replace("+00:00", "Z"),
            "threat_count": 2,
            "risk_level": "high",
        },
        {
            "edge_id": "edge2",
            "display_name": "Edge 2",
            "status": "online",
            "location": "Singapore Rack B",
            "last_reported_at": (now - timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
            "threat_count": 0,
            "risk_level": "low",
        },
    ]
```

模拟数据的生成遵循**一致性约束**:时间戳使用 UTC ISO 8601 格式、ID 符合命名规范、统计指标互相匹配(如 `normal_flows_dropped = total_flows - anomaly_flows_detected`),确保前端展示时不会出现数据冲突。

Sources: [central_client.py](console/backend/app/central_client.py#L456-L477), [central_client.py](console/backend/app/central_client.py#L480-L554), [central_client.py](console/backend/app/central_client.py#L606-L632)

## 集成模式与控制面 API 暴露

console backend 的 `main.py` 将代理层实例化为全局对象 `central_agent_client`,通过 FastAPI 路由将代理方法暴露为 RESTful API,形成**控制面统一入口**。所有控制面请求都经过代理层,实现日志记录、异常捕获、格式转换的集中管理。

**控制面 API 端点映射表**:

| 前端请求路径 | 后端处理函数 | 代理方法 | 超时配置 |
|------------|-------------|---------|---------|
| `GET /api/edges` | `get_edges()` | `list_edges()` | 30s (普通请求) |
| `GET /api/edges/{edge_id}/reports/latest` | `get_latest_edge_report()` | `get_latest_report()` | 30s |
| `GET /api/edges/{edge_id}/reports` | `get_edge_reports()` | `list_edge_reports()` | 30s |
| `POST /api/edges/{edge_id}/analyze` | `analyze_edge()` | `analyze_edge()` | 120s (分析请求) |
| `POST /api/network/analyze` | `analyze_network()` | `analyze_network()` | 120s |
| `GET /api/cases` | `get_cases()` | `list_cases()` | 30s |
| `GET /api/cases/{case_id}` | `get_case()` | `get_case()` | 30s |
| `POST /api/cases/{case_id}/review` | `review_case()` | `trigger_case_review()` | 120s |
| `GET /api/corrections` | `get_corrections()` | `list_corrections()` | 30s |

**代理实例初始化代码**:

```python
# console/backend/app/main.py
CENTRAL_AGENT_URL = os.getenv("CENTRAL_AGENT_URL", "http://central-agent:8003")
central_agent_client = CentralAgentClient(CENTRAL_AGENT_URL, logger)

@app.get("/api/edges")
async def get_edges() -> List[Dict[str, Any]]:
    return central_agent_client.list_edges()

@app.post("/api/network/analyze")
async def analyze_network(request: NetworkAnalyzeBody | None = None) -> Dict[str, Any]:
    edge_ids = request.edge_ids if request else None
    return central_agent_client.analyze_network(edge_ids=edge_ids or None)
```

这种**单一实例 + 直接委托**的集成模式,避免了每个请求重新创建 HTTP 客户端的开销,同时集中了所有对 central-agent 的访问路径,便于实施统一的监控、重试、熔断策略。

Sources: [main.py](console/backend/app/main.py#L44-L46), [main.py](console/backend/app/main.py#L569-L613)

## 设计意图与架构价值

中心客户端代理模式的设计意图源于三层核心考量:

**1. 服务解耦与故障隔离**

控制台前端不应直接依赖 central-agent 的具体 API 契约,避免 central-agent 重构或部署变更导致前端大面积修改。代理层作为**防腐层**(Anti-Corruption Layer),在 central-agent API 变更时只需修改代理方法的转换逻辑,前端代码保持稳定。

**2. 降级保障与用户体验**

central-agent 作为核心编排服务,可能因负载过高、网络分区或部署滚动更新而短暂不可用。代理层通过返回预定义模拟数据,确保控制台前端始终有数据展示,避免空白页面或错误提示,维持用户体验的**渐进降级**(Graceful Degradation)。

**3. 数据适配与视图统一**

central-agent 返回的是归档格式,包含原始事件包、证据句柄等完整数据;控制台前端需要的是**视图格式**,强调威胁摘要、风险等级、时间线等展示字段。代理层承担数据适配职责,将内部存储模型转换为 UI 友好结构,避免前端重复实现转换逻辑。

**与其他代理模式的对比**:

| 模式类型 | 应用场景 | 数据流向 | 失败策略 |
|---------|---------|---------|---------|
| **中心客户端代理** (本模式) | console → central-agent | 双向(查询 + 触发) | 返回模拟数据 |
| **边缘客户端代理** (edge_client.py) | central-agent → edge-agent | 双向(取证 + 下发) | 抛出 HTTPException |
| **共享模型服务代理** (central-edge-model-service) | edge-agent → LLM 推理 | 单向(请求推理) | 返回错误响应 |

中心客户端代理的独特之处在于**降级返回模拟数据**,而非直接向上抛出异常,这是基于控制台用户体验优先的设计决策——用户看到模拟数据仍可理解系统状态,而看到 503 错误则可能认为整个系统崩溃。

Sources: [architecture.md](docs/design-docs/architecture.md#L29-L47), [edge_client.py](central-agent/app/edge_client.py#L25-L106)

## 扩展点与演进方向

当前代理模式已具备生产可用的稳定性保障,但在以下维度存在扩展空间:

**监控与可观测性增强**

代理层目前仅通过 `logger.warning()` 记录降级事件,缺乏结构化指标暴露。可引入 Prometheus 计数器统计降级触发次数、响应延迟分布、central-agent 可用性 SLO,为运维团队提供主动告警能力。

**智能降级策略**

当前降级策略是**静态模拟数据**,无法反映真实系统状态。可扩展为**缓存降级**:代理层缓存 central-agent 最近一次成功响应,服务不可用时返回缓存数据 + 过期标记,让前端识别数据时效性。

**断路器模式集成**

对于频繁降级的场景,代理层可集成断路器模式,当 central-agent 失败率达到阈值时,自动跳过 HTTP 调用,直接返回降级数据,避免雪崩效应和资源浪费。

**配置化超时策略**

当前超时配置硬编码为 30s/120s,可通过环境变量或配置中心实现动态调整,适配不同网络环境和负载场景。