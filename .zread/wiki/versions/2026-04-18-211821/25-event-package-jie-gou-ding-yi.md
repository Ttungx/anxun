Event Package 是边缘智能体与中心智能体之间的**主协作契约**，承载单次威胁事件的标准化上报数据。该结构设计遵循"最小必要信息"原则，在保证研判完整性的同时，通过证据分层与检索句柄机制实现带宽敏感的数据传输策略。Event Package 通过 Pydantic 模型进行严格校验，确保端云数据边界清晰，禁止原始网络载荷数据（pcap、payload、raw bytes）上传至中心侧。

Sources: [models.py](central-agent/app/models.py#L94-L131), [report_mapper.py](edge-agent/app/report_mapper.py#L151-L228)

## 核心架构定位

Event Package 在三层架构中扮演承上启下的数据契约角色：边缘侧负责从原始网络流量中提取结构化事件特征并构建 Event Package，中心侧接收后进行跨边缘关联分析与复核闭环。该契约定义了六个核心数据模块，每个模块承担不同的信息密度职责，形成从轻量摘要到可检索证据的渐进式信息层次。

```mermaid
graph TD
    A[边缘侧威胁检测] --> B[Event Package 构建]
    B --> C{六大核心模块}
    
    C --> D[identity<br/>事件唯一标识]
    C --> E[flow_summary<br/>五元组与统计]
    C --> F[edge_assessment<br/>边缘判定结果]
    C --> G[lightweight_evidence<br/>轻量证据特征]
    C --> H[local_context<br/>本地上下文]
    C --> I[retrieval_handle<br/>证据检索句柄]
    
    D --> J[中心侧接收<br/>EventPackageIn]
    E --> J
    F --> J
    G --> J
    H --> J
    I --> J
    
    J --> K[证据缓存查询<br/>按需拉取详细信息]
    K --> L[跨边缘关联分析]
    L --> M[复核闭环<br/>动作下发]
    
    style B fill:#e1f5ff
    style J fill:#fff4e1
    style K fill:#f3e5f5
```

Sources: [api_specs.md](docs/references/api_specs.md#L380-L445), [main.py](edge-agent/app/main.py#L323-L360)

## 结构定义详解

### 外层信封字段

Event Package 外层包含事件标识元数据，用于中心侧快速索引与路由：

| 字段 | 类型 | 必填 | 说明 | 校验规则 |
|------|------|------|------|---------|
| `edge_id` | string | ✓ | 边缘节点标识 | 1-128字符，strip后非空 |
| `event_id` | string | ✓ | 事件唯一标识 | 1-128字符，strip后非空 |
| `flow_id` | string | ✓ | 流唯一标识 | 1-128字符，strip后非空 |
| `session_id` | string | ✓ | 会话标识 | 1-128字符，strip后非空 |
| `case_id` | string | ✗ | 案件关联ID | 1-128字符，可选字段 |
| `source` | string | ✗ | 数据源标识 | 默认"edge-agent"，最大128字符 |
| `reported_at` | datetime | ✗ | 边缘上报时间戳 | ISO 8601格式，缺失时使用中心接收时间 |
| `event` | EventEnvelope | ✓ | 事件核心载荷 | 六模块结构化数据 |

Sources: [models.py](central-agent/app/models.py#L94-L131)

### event.identity 模块

事件身份标识模块提供全局唯一的三层标识符，支持中心侧进行事件溯源与去重：

```json
{
  "identity": {
    "event_id": "event-001",
    "edge_id": "edge1",
    "flow_id": "flow-001",
    "session_id": "session-001"
  }
}
```

该模块通过事件ID、边缘ID、流ID、会话ID的组合形成**全局唯一标识符**，确保分布式环境下的事件可追溯性。中心侧使用 `event_id` 作为主键进行事件去重，当检测到重复 `event_id` 时返回 HTTP 409 冲突状态，防止重复上报导致的误判风险。

Sources: [models.py](central-agent/app/models.py#L133-L146), [central_reporter.py](edge-agent/app/central_reporter.py#L77-L104)

### event.flow_summary 模块

流摘要模块封装五元组信息与基础流量统计，为中心侧提供网络通信全景视图：

| 字段 | 类型 | 说明 | 示例值 |
|------|------|------|-------|
| `src_ip` | string | 源IP地址 | "192.168.1.10" |
| `dst_ip` | string | 目的IP地址 | "203.0.113.8" |
| `src_port` | integer | 源端口 | 49231 |
| `dst_port` | integer | 目的端口 | 53 |
| `protocol` | string | 协议类型 | "UDP" |
| `packet_count` | integer | 数据包数量 | 18 |
| `byte_count` | integer | 字节总数 | 2048 |

流摘要数据直接来源于边缘侧的**五元组重组引擎**，经过 SVM 过滤与 LLM 分类后保留核心网络特征。该模块禁止包含原始载荷或数据包十六进制数据，仅保留统计特征与通信元数据。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L182-L190), [security.py](central-agent/app/security.py#L10-L25)

### event.edge_assessment 模块

边缘评估模块承载边缘智能体的威胁判定结果，是中心侧复核决策的核心依据：

```json
{
  "edge_assessment": {
    "edge_label": "Botnet",
    "edge_confidence": 0.78,
    "svm_score": 0.91,
    "llm_label": "C2 Beaconing",
    "llm_confidence": null,
    "rule_hits": [],
    "feature_summary": {},
    "model_versions": {
      "edge_agent": "1.0.0",
      "llm_model": "Qwen3.5-0.8B"
    }
  }
}
```

**标签层次结构**：`edge_label` 为 SVM+LLM 综合判定的主标签（如 Botnet、Malware），`llm_label` 为 LLM 提供的细粒度分类（如 C2 Beaconing、DNS Tunneling）。置信度采用 [0, 1] 区间的浮点数，0.9+ 为高置信，0.7-0.9 为中置信，低于 0.7 为低置信。`model_versions` 记录边缘侧使用的模型版本，支持模型漂移检测与版本审计。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L191-L206), [models.py](central-agent/app/models.py#L133-L146)

### event.lightweight_evidence 模块

轻量证据模块提供威胁判定的关键特征摘要，在不暴露原始数据的前提下支持快速研判：

| 字段 | 类型 | 说明 | 数据来源 |
|------|------|------|---------|
| `key_tokens` | array | 流量分词的关键token | 跨模态分词引擎 |
| `protocol_anomalies` | array | 协议异常特征列表 | LLM分类推理 |
| `behavior_summary` | string | 行为模式摘要文本 | LLM分析输出 |
| `sanitized_snippets` | array | 脱敏后的流量片段 | 安全脱敏处理 |
| `statistical_features` | object | 统计特征字典 | 流重组统计模块 |

`sanitized_snippets` 字段经过**严格脱敏处理**，移除敏感信息（如用户凭证、IP内网段）后再上传。该设计既保留了异常模式特征，又符合端云数据安全红线要求。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L207-L215), [security.py](central-agent/app/security.py#L10-L25)

### event.local_context 模块

本地上下文模块提供边缘侧的时序与空间关联信息，支持单节点威胁叙事构建：

```json
{
  "local_context": {
    "similar_event_count": 1,
    "source_burst_score": null,
    "destination_burst_score": null,
    "is_first_seen": true,
    "impacted_host_count": 1,
    "recent_neighbor_events": []
  }
}
```

`similar_event_count` 记录相似事件的历史出现次数，用于判断是否为**重复威胁模式**。`is_first_seen` 标识是否为首次发现的事件类型，配合 `recent_neighbor_events` 提供时间窗口内的关联事件线索。burst_score 系列字段保留用于突发流量检测，当前版本为 null 表示功能待激活。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L216-L224)

### event.retrieval_handle 模块

检索句柄模块是 Event Package 的**带宽优化核心机制**，通过分层证据缓存实现按需拉取：

```json
{
  "retrieval_handle": {
    "evidence_id": "evidence-001",
    "cache_ttl_seconds": 900,
    "available_levels": [
      "summary_plus",
      "evidence_plus",
      "correlated_flows",
      "raw_window"
    ],
    "max_raw_window_seconds": 10,
    "supports_correlated_flows": true,
    "supports_followup_tracking": true
  }
}
```

**四层证据检索体系**：

| 层级 | 说明 | 包含内容 | 带宽占用 |
|------|------|---------|---------|
| `summary_plus` | 基础摘要层 | 事件标题、威胁计数、边缘标签 | 极低（<1KB） |
| `evidence_plus` | 证据增强层 | 主威胁详情、统计指标、度量数据 | 低（1-5KB） |
| `correlated_flows` | 关联流层 | 同事件关联的所有流信息 | 中（5-20KB） |
| `raw_window` | 原始窗口层 | 时间窗口内的脱敏流量片段 | 高（需审批） |

中心侧根据复核需求选择合适的证据层级，通过 `GET /api/v1/events/{event_id}/context?level={level}` 接口按需拉取。`cache_ttl_seconds` 默认 900 秒（15分钟），由边缘侧证据缓存管理，超时后证据自动清理。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L225-L228), [evidence_cache.py](edge-agent/app/evidence_cache.py#L7-L81), [deployment.md](docs/references/deployment.md#L95-L100)

## 数据流转与校验机制

### 边缘侧构建流程

Event Package 的构建发生在边缘检测工作流的**第五阶段**，由 `attach_central_reporting` 函数触发：

```mermaid
sequenceDiagram
    participant FP as FlowProcessor
    participant SVM as SVM Filter
    participant LLM as LLM Classifier
    participant IC as IncidentAggregator
    participant RM as ReportMapper
    participant EC as EvidenceCache
    participant CR as CentralReporter
    
    FP->>FP: 流重组+双重截断
    FP->>SVM: 32维特征向量
    SVM->>LLM: 异常流量初筛
    LLM->>IC: 分类结果
    IC->>IC: 威胁聚合
    
    IC->>RM: build_event_package()
    RM->>RM: 提取六模块数据
    RM->>RM: 构建retrieval_handle
    
    RM->>EC: _cache_event_evidence()
    EC->>EC: 分层缓存证据数据
    
    RM->>CR: report_event()
    CR->>CR: POST /api/v1/events
    CR-->>RM: 返回event_id与case_id
```

构建过程严格遵循**数据最小化原则**：仅提取威胁相关的结构化特征，禁止原始网络数据进入 Event Package。`build_event_package` 函数对缺失字段执行安全降级（如空标签默认为"Unknown"），确保异常数据不会阻断上报流程。

Sources: [main.py](edge-agent/app/main.py#L310-L360), [report_mapper.py](edge-agent/app/report_mapper.py#L151-L228)

### 中心侧校验流程

中心智能体通过 Pydantic 模型 `EventPackageIn` 执行严格校验，所有字段验证失败均返回 HTTP 422 错误：

```mermaid
flowchart TD
    A[接收Event Package] --> B{外层字段校验}
    B -->|失败| C[HTTP 422: 字段缺失/格式错误]
    B -->|成功| D{security.py深度扫描}
    
    D -->|发现禁止字段| E[HTTP 400: 禁止字段<br/>pcap/payload/raw bytes]
    D -->|通过| F{event六模块校验}
    
    F -->|模块缺失| G[HTTP 422: 必填模块为空]
    F -->|通过| H{去重检查}
    
    H -->|event_id冲突| I[HTTP 409: EVENT_ID_CONFLICT]
    H -->|通过| J[创建案件case_id]
    
    J --> K[存储至case_events表]
    K --> L[返回成功响应]
    
    style C fill:#ffebee
    style E fill:#ffebee
    style I fill:#fff3e0
    style L fill:#e8f5e9
```

**安全校验引擎** (`security.py`) 递归扫描所有字段，禁止以下变体形式出现：
- `pcap`, `pcapbase64`, `pcapbytes`, `pcapfile`
- `payload`, `payloadbase64`, `payloadbytes`, `payloadhex`
- `rawpackets`, `packetbytes`, `packethex`
- 任何包含"payload"或"pcap"的字段名（不区分大小写）

Sources: [models.py](central-agent/app/models.py#L94-L131), [security.py](central-agent/app/security.py#L27-L54), [storage.py](central-agent/app/storage.py#L139-L213)

### 证据缓存与按需拉取

边缘侧证据缓存采用**分层存储架构**，根据中心侧请求动态返回不同详细程度的证据数据：

```python
# EvidenceCache.get() 方法实现逻辑
if level == "summary_plus":
    return {"summary": cached_summary}
elif level == "evidence_plus":
    return {"summary": summary, "evidence": cached_evidence}
elif level == "correlated_flows":
    return {
        "summary": summary,
        "evidence": evidence,
        "correlated_flows": cached_correlated_flows
    }
elif level == "raw_window":
    return {
        "summary": summary,
        "evidence": evidence,
        "correlated_flows": correlated_flows,
        "raw_window": cached_raw_window
    }
```

缓存键由 `(event_id, evidence_id)` 二元组构成，TTL 默认 900 秒。中心侧通过 `GET /api/v1/events/{event_id}/context?evidence_id={eid}&level={level}` 接口拉取证据时，边缘侧返回该层级及以下所有层级的累积数据。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L44-L71), [api_specs.md](docs/references/api_specs.md#L380-L445)

## 与历史归档契约的关系

Event Package 作为当前主协作契约，与历史归档契约 `EdgeReportIn` 形成互补关系：

| 维度 | Event Package | Edge Report |
|------|--------------|-------------|
| **数据粒度** | 单事件级别 | 多威胁聚合 |
| **上报时机** | 每次威胁检测后立即上报 | 周期性批量归档 |
| **证据拉取** | 支持分层检索句柄 | 无句柄机制 |
| **中心侧处理** | 触发案件编排与复核 | 仅存储用于历史查询 |
| **主要用途** | 实时威胁协作 | 合规审计与趋势分析 |

Event Package 的 `event_id` 与 Edge Report 的 `report_id` 为独立命名空间，互不冲突。中心侧同时维护两个数据表：`case_events` 存储事件包，`reports` 存储历史报告。

Sources: [api_specs.md](docs/references/api_specs.md#L480-L500), [storage.py](central-agent/app/storage.py#L14-L80)

## 典型数据示例

以下展示一个完整的 Event Package 示例，包含 DNS 隧道威胁的检测结果：

```json
{
  "edge_id": "edge-beijing-01",
  "event_id": "event-20260412-001",
  "flow_id": "flow-dns-tunnel-001",
  "session_id": "session-malware-communication",
  "case_id": null,
  "source": "edge-agent",
  "reported_at": "2026-04-12T14:30:00Z",
  "event": {
    "identity": {
      "event_id": "event-20260412-001",
      "edge_id": "edge-beijing-01",
      "flow_id": "flow-dns-tunnel-001",
      "session_id": "session-malware-communication"
    },
    "flow_summary": {
      "src_ip": "192.168.100.50",
      "dst_ip": "203.0.113.77",
      "src_port": 53421,
      "dst_port": 53,
      "protocol": "UDP",
      "packet_count": 156,
      "byte_count": 8192
    },
    "edge_assessment": {
      "edge_label": "DNS Tunneling",
      "edge_confidence": 0.92,
      "svm_score": 0.88,
      "llm_label": "DNS Exfiltration",
      "llm_confidence": 0.95,
      "rule_hits": ["long_domain_name", "high_query_rate"],
      "feature_summary": {
        "avg_domain_length": 47,
        "unique_subdomains": 89,
        "entropy_score": 4.2
      },
      "model_versions": {
        "edge_agent": "1.2.0",
        "llm_model": "Qwen3.5-0.8B"
      }
    },
    "lightweight_evidence": {
      "key_tokens": ["dns", "txt", "query", "subdomain"],
      "protocol_anomalies": ["excessive_txt_queries", "abnormal_domain_length"],
      "behavior_summary": "High-frequency DNS TXT queries with random subdomain patterns",
      "sanitized_snippets": ["<base64-encoded-sanitized-data>"],
      "statistical_features": {
        "query_rate_per_second": 12.3,
        "response_ratio": 0.98
      }
    },
    "local_context": {
      "similar_event_count": 3,
      "source_burst_score": 0.75,
      "destination_burst_score": null,
      "is_first_seen": false,
      "impacted_host_count": 1,
      "recent_neighbor_events": ["event-20260411-098", "event-20260410-045"]
    },
    "retrieval_handle": {
      "evidence_id": "evidence-20260412-001",
      "cache_ttl_seconds": 900,
      "available_levels": [
        "summary_plus",
        "evidence_plus",
        "correlated_flows",
        "raw_window"
      ],
      "max_raw_window_seconds": 10,
      "supports_correlated_flows": true,
      "supports_followup_tracking": true
    }
  }
}
```

Sources: [api_specs.md](docs/references/api_specs.md#L391-L445), [test_report_mapper.py](edge-agent/tests/test_report_mapper.py#L129-L188)

## 工程实现注意事项

### 字段缺失的防御性处理

`build_event_package` 函数对所有可能缺失的字段执行**安全降级策略**：
- 空字符串标签自动替换为 `"Unknown"`
- 缺失的数值字段设置为 `null`（不影响 JSON 序列化）
- 空列表字段初始化为 `[]`（避免 null 引用异常）
- 无效的置信度值转换为 `0.0`（确保数值范围有效）

这种防御性设计确保即使上游检测模块产生不完整数据，Event Package 构建仍能成功完成，避免中断整个检测流水线。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L11-L149)

### 跨版本兼容性

Event Package 结构遵循**向后兼容原则**：
- 新增字段必须提供默认值或标记为可选
- 现有字段类型不可变更（只允许扩展枚举值）
- 废弃字段保留至少一个大版本周期

`model_versions` 字段用于追踪边缘侧模型版本，当检测到模型升级导致判定差异时，中心侧可基于版本信息进行漂移分析。

Sources: [models.py](central-agent/app/models.py#L133-L146)

### 性能与带宽考量

Event Package 的设计目标是将单事件上报控制在 **5KB 以内**，典型事件包大小为 1-3KB。通过检索句柄机制，日常研判仅需轻量证据，仅在复杂案件或人工复核时才拉取 `correlated_flows` 或 `raw_window` 层级数据。该设计在高并发场景下可节省 **70-90%** 的端云带宽消耗。

Sources: [design-docs/traffic-tokenization.md](docs/design-docs/traffic-tokenization.md), [deployment.md](docs/references/deployment.md#L85-L100)

---

**延伸阅读**：了解证据检索句柄的详细层级定义与数据边界，参见 [Retrieval Handle 与证据级别](26-retrieval-handle-yu-zheng-ju-ji-bie)。探索中心侧如何基于 Event Package 进行跨边缘关联分析，参见 [跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)。