案件查询与复核接口是中心智能体面向控制台的核心控制面 API，提供案件生命周期管理、跨边缘关联分析、智能复核闭环以及纠正记录追溯能力。这套接口将边缘上传的威胁事件聚合为案件对象，通过 LLM 智能分析完成标签确认或纠正，并以结构化时间线记录整个研判过程，支撑前端可视化展示与安全运营决策。

## 接口总览与通信拓扑

案件查询与复核接口位于 `central-agent` 服务中，通过 `console` 后端代理对外暴露。控制台前端不直接调用中心智能体，而是通过 `console/backend/app/central_client.py` 进行请求转发和视图模型适配，确保统一的入口管控与协议边界。

```mermaid
flowchart TB
    subgraph Client["操作终端"]
        FE["控制台前端<br/>React SPA"]
    end
    
    subgraph Console["控制台服务 :3000"]
        BE["后端 API<br/>FastAPI"]
        CC["中心客户端代理<br/>central_client.py"]
    end
    
    subgraph Central["中心智能体 :8003"]
        CA["案件管理 API<br/>main.py"]
        RL["复核闭环引擎<br/>review_loop.py"]
        ST["持久化存储<br/>storage.py"]
    end
    
    subgraph Edge["边缘智能体集群"]
        E1["edge-agent-1"]
        E2["edge-agent-2"]
        EC["边缘客户端<br/>edge_client.py"]
    end
    
    FE -->|"案件列表/详情查询"| BE
    BE -->|"代理转发"| CC
    CC -->|"HTTP REST"| CA
    
    FE -->|"触发复核"| BE
    BE -->|"代理转发"| CC
    CC -->|"POST /review"| CA
    CA -->|"启动闭环"| RL
    
    RL -->|"回拉证据"| EC
    EC -->|"GET /context"| E1
    EC -->|"GET /context"| E2
    
    RL -->|"下发动作"| EC
    EC -->|"POST /actions"| E1
    
    RL -->|"记录结果"| ST
    CA -->|"查询数据"| ST
    
    ST -->|"SQLite<br/>cases/events<br/>corrections"| CA
```

**核心端点清单**：

| 端点 | 方法 | 功能 | 响应模型 |
|------|------|------|---------|
| `/api/v1/cases` | GET | 案件列表查询 | CaseListResponse |
| `/api/v1/cases/{case_id}` | GET | 案件详情查询 | CaseDetailResponse |
| `/api/v1/cases/{case_id}/review` | POST | 触发复核闭环 | CaseReviewResponse |
| `/api/v1/corrections` | GET | 纠正记录列表 | CorrectionListResponse |

Sources: [main.py](central-agent/app/main.py#L184-L227), [api_specs.md](docs/references/api_specs.md#L129-L312)

## 案件列表查询接口

**GET `/api/v1/cases`** 提供案件集合的分页查询能力，返回最近更新的案件记录列表。该接口按 `updated_at` 倒序排列，优先展示活跃案件，支持安全运营人员快速定位需要关注的威胁案件。

**查询参数**：

| 参数 | 类型 | 默认值 | 约束 | 说明 |
|------|------|--------|------|------|
| limit | int | 20 | 1 ≤ limit ≤ 100 | 返回记录数量上限 |

**响应结构**：

```json
{
  "cases": [
    {
      "case_id": "case-001",
      "primary_event_id": "event-001",
      "status": "new",
      "priority": "medium",
      "edge_ids": ["edge1"],
      "opened_at": "2026-04-12T10:00:00+00:00",
      "updated_at": "2026-04-12T10:00:10+00:00",
      "final_label": null,
      "final_confidence": null,
      "resolution_reason": null
    }
  ]
}
```

**字段说明**：

- **case_id**: 案件唯一标识符，UUID 格式或显式指定
- **primary_event_id**: 案件的首个事件 ID，作为案件创建锚点
- **status**: 案件状态枚举，`new` 表示待研判，`resolved` 表示已裁决
- **priority**: 优先级等级，根据威胁严重度动态计算
- **edge_ids**: 涉及的边缘节点 ID 列表，跨边缘案件会包含多个值
- **final_label / final_confidence**: 仅在 `status=resolved` 时填充，记录最终裁决标签与置信度

Sources: [main.py](central-agent/app/main.py#L184-L188), [storage.py](central-agent/app/storage.py#L248-L261), [models.py](central-agent/app/models.py#L313-L335)

## 案件详情查询接口

**GET `/api/v1/cases/{case_id}`** 返回单个案件的完整视图，包含事件列表、时间线记录、跨边缘关联摘要以及最新复核结果。这是控制台案件详情页的核心数据源，支撑事件溯源、关联信号可视化和复核历史追溯。

**路径参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| case_id | str | 案件唯一标识符 |

**响应结构**：

```json
{
  "case_id": "case-001",
  "primary_event_id": "event-001",
  "status": "resolved",
  "priority": "high",
  "edge_ids": ["edge1", "edge2"],
  "opened_at": "2026-04-12T10:00:00+00:00",
  "updated_at": "2026-04-12T10:01:30+00:00",
  "final_label": "C2",
  "final_confidence": 0.93,
  "resolution_reason": "Cross-edge signals indicate coordinated beaconing.",
  "correlation_summary": {
    "case_id": "case-001",
    "event_count": 2,
    "edge_count": 2,
    "edge_ids": ["edge1", "edge2"],
    "label_counts": {"Botnet": 2},
    "cross_edge_signal_count": 2,
    "cross_edge_signals": [
      {
        "signal_type": "shared_identity",
        "signal_key": "host_id",
        "signal_value": "host_id:workstation-7",
        "edge_ids": ["edge1", "edge2"],
        "event_ids": ["event-501", "event-502"],
        "source_paths": ["event.identity.host_id"]
      },
      {
        "signal_type": "shared_ioc",
        "signal_key": "ioc",
        "signal_value": "dns:bad.example",
        "edge_ids": ["edge1", "edge2"],
        "event_ids": ["event-501", "event-502"],
        "source_paths": ["event.lightweight_evidence.iocs[]"]
      }
    ],
    "time_window": {
      "first_reported_at": "2026-04-14T10:00:00Z",
      "last_reported_at": "2026-04-14T10:04:00Z",
      "window_seconds": 240
    }
  },
  "events": [
    {
      "event_id": "event-001",
      "edge_id": "edge1",
      "flow_id": "flow-001",
      "session_id": "session-001",
      "reported_at": "2026-04-12T10:00:00+00:00",
      "received_at": "2026-04-12T10:00:01+00:00",
      "event": {}
    }
  ],
  "timeline": [
    {
      "entry_type": "event_ingested",
      "payload": {"event_id": "event-001", "edge_id": "edge1"}
    },
    {
      "entry_type": "case_reviewed",
      "payload": {
        "decision": "correct",
        "final_label": "C2",
        "final_confidence": 0.93,
        "resolution_reason": "Cross-edge signals indicate coordinated beaconing."
      }
    }
  ],
  "review": {
    "decision": "correct",
    "review_scope": "cross_edge",
    "signal_count": 2,
    "correlated_edge_ids": ["edge1", "edge2"],
    "top_signals": [
      {"signal_type": "shared_identity", "signal_value": "host_id:workstation-7"}
    ]
  }
}
```

**关联摘要核心字段**：

- **cross_edge_signals**: 跨边缘共享信号列表，包括共享身份标识和共享 IOC
- **time_window**: 案件时间窗口，计算首个事件到最后事件的跨度秒数
- **label_counts**: 各边缘标签统计，用于标签一致性判断

**错误响应**：当案件不存在时，返回 HTTP 404：

```json
{
  "status": "error",
  "error_code": "CASE_NOT_FOUND",
  "message": "Case `case-999` does not exist."
}
```

Sources: [main.py](central-agent/app/main.py#L191-L211), [storage.py](central-agent/app/storage.py#L243-L340), [models.py](central-agent/app/models.py#L64-L79)

## 案件复核触发接口

**POST `/api/v1/cases/{case_id}/review`** 是案件研判的核心入口，触发 `ReviewLoop` 执行智能复核闭环。该接口不接收请求体参数，直接启动对指定案件的完整复核流程，包括证据回拉、LLM 分析、裁决记录和动作下发。

**复核闭环流程**：

```mermaid
flowchart TD
    START["复核启动"] -->|"获取案件数据"| LOAD["加载案件与事件列表"]
    
    LOAD -->|"构建关联"| CORR["计算跨边缘关联摘要<br/>shared_identity / shared_ioc"]
    
    CORR -->|"检查信号强度"| CHECK{"边缘信号是否<br/>足够清晰?"}
    
    CHECK -->|"信号薄弱"| PENDING{"是否已有<br/>pending context请求?"}
    
    PENDING -->|"无pending请求"| REQUEST["向边缘请求更多上下文<br/>GET /events/{id}/context"]
    REQUEST -->|"下发增强观测"| ACTION1["POST /actions<br/>increase_observation"]
    ACTION1 -->|"返回决策"| DECISION1["decision: request_more_context"]
    
    PENDING -->|"已有pending"| LLM["调用 LLM 分析<br/>scope=case"]
    
    CHECK -->|"信号充足"| LLM
    
    LLM -->|"分析结果"| ANALYZE{"LLM是否<br/>需要更多上下文?"}
    
    ANALYZE -->|"requires_more_context"| REQUEST
    
    ANALYZE -->|"分析完成"| RESOLVE["裁决案件<br/>resolve_case()"]
    
    RESOLVE -->|"对比边缘标签"| COMPARE{"final_label ==<br/>edge_label?"}
    
    COMPARE -->|"标签一致"| CONFIRM["decision: confirm<br/>记录时间线"]
    
    COMPARE -->|"标签不一致"| CORRECT["decision: correct<br/>插入纠正记录"]
    
    CORRECT -->|"高置信度"| TRACK{"置信度≥0.90<br/>且支持追踪?"}
    
    TRACK -->|"满足条件"| ACTION2["POST /actions<br/>track_entity"]
    
    TRACK -->|"不满足"| END["复核完成"]
    ACTION2 --> END
    CONFIRM --> END
    DECISION1 --> END
```

**响应结构**：复核响应根据决策类型返回不同结构：

**决策类型一：confirm（确认边缘标签）**

```json
{
  "case_id": "case-001",
  "decision": "confirm",
  "final_label": "Botnet",
  "final_confidence": 0.89,
  "reason": "Edge label already matches available evidence.",
  "context": {
    "review_scope": "single_edge",
    "correlated_edge_ids": ["edge1"],
    "signal_count": 0,
    "top_signals": []
  }
}
```

**决策类型二：correct（纠正边缘标签）**

```json
{
  "case_id": "case-001",
  "decision": "correct",
  "final_label": "C2",
  "final_confidence": 0.92,
  "reason": "Cross-edge behavior matches C2 beaconing.",
  "context": {
    "review_scope": "cross_edge",
    "signal_count": 2,
    "correlated_edge_ids": ["edge1", "edge2"],
    "top_signals": [
      {"signal_type": "shared_identity", "signal_value": "host_id:workstation-7"}
    ]
  }
}
```

**决策类型三：request_more_context（请求补充证据）**

```json
{
  "case_id": "case-001",
  "decision": "request_more_context",
  "context": {
    "reason": "edge_signal_low",
    "event_id": "event-001",
    "evidence_id": "evidence-001",
    "level": "summary_plus",
    "response": {
      "event_id": "event-001",
      "evidence_id": "evidence-001",
      "level": "summary_plus",
      "payload": {"summary": {"packet_count": 8}}
    }
  }
}
```

**复核决策逻辑**：

| 触发条件 | 决策类型 | 后续动作 |
|---------|---------|---------|
| 边缘标签为 `unknown/other/uncertain` | request_more_context | 请求证据 + 下发 increase_observation |
| 轻量证据信号数 < 2 | request_more_context | 请求证据 + 下发 increase_observation |
| LLM 分析返回 `requires_more_context` | request_more_context | 请求证据 + 下发 increase_observation |
| final_label == edge_label | confirm | 记录时间线，案件标记 resolved |
| final_label != edge_label | correct | 插入纠正记录，案件标记 resolved |
| 置信度 ≥ 0.90 且支持追踪 | confirm/correct + track_entity | 下发 track_entity 动作 |

Sources: [main.py](central-agent/app/main.py#L214-L217), [review_loop.py](central-agent/app/review_loop.py#L56-L200), [api_specs.md](docs/references/api_specs.md#L252-L287)

## 纠正记录查询接口

**GET `/api/v1/corrections`** 返回边缘标签被中心纠正的历史记录列表。纠正记录是复核闭环的重要产物，用于追溯标签修正原因、评估边缘模型准确率、优化守卫规则引擎。

**查询参数**：

| 参数 | 类型 | 默认值 | 约束 | 说明 |
|------|------|--------|------|------|
| limit | int | 20 | 1 ≤ limit ≤ 100 | 返回记录数量上限 |

**响应结构**：

```json
{
  "records": [
    {
      "record_id": "corr-001",
      "case_id": "case-001",
      "event_id": "event-001",
      "edge_id": "edge1",
      "flow_id": "flow-001",
      "edge_label": "Botnet",
      "edge_confidence": 0.76,
      "central_label": "C2",
      "central_confidence": 0.93,
      "correction_reason": "Cross-edge signals indicate coordinated beaconing.",
      "initial_evidence_summary": {},
      "retrieved_context_summary": {},
      "model_versions": {},
      "review_status": "confirmed",
      "created_at": "2026-04-12T10:05:00+00:00"
    }
  ]
}
```

**纠正记录字段解析**：

- **edge_label / edge_confidence**: 边缘智能体的原始判断
- **central_label / central_confidence**: 中心 LLM 的纠正结果
- **correction_reason**: 纠正当时的推理依据，由 LLM 分析生成
- **initial_evidence_summary**: 边缘上传的轻量证据摘要
- **retrieved_context_summary**: 回拉证据的摘要（如有）
- **model_versions**: 参与分析的模型版本记录
- **review_status**: 纠正记录状态，`confirmed` 表示已确认生效

Sources: [main.py](central-agent/app/main.py#L220-L226), [storage.py](central-agent/app/storage.py#L607-L623), [models.py](central-agent/app/models.py#L169-L214)

## 案件时间线机制

案件时间线是记录案件生命周期事件的结构化日志，通过 `case_timeline` 表持久化。时间线采用追加写入模式，按时间顺序记录证据请求、复核裁决、动作下发等关键事件，支撑事件溯源和审计追溯。

**时间线入口类型**：

| entry_type | 触发时机 | payload 关键字段 |
|------------|---------|-----------------|
| event_ingested | 事件上传时 | event_id, edge_id, flow_id, session_id |
| context_requested | 请求补充证据时 | reason, evidence_id, level, response |
| context_received | 证据回拉完成时 | evidence_id, payload |
| context_attached | 证据附加到案件时 | evidence_id, event_id |
| case_reviewed | 复核裁决完成时 | decision, final_label, resolution_reason |
| edge_action_dispatched | 下发边缘动作时 | action_type, edge_id, response |

**时间线查询特性**：案件详情接口返回的时间线按时间正序排列（先发生的事件在前），并通过 `_latest_review_entry()` 函数提取最近一次复核结果填充到 `review` 字段，避免前端二次解析时间线。

Sources: [storage.py](central-agent/app/storage.py#L528-L544), [main.py](central-agent/app/main.py#L345-L354)

## 跨边缘关联信号分析

案件详情中的 `correlation_summary` 字段由 `build_correlation_summary()` 方法计算，提取跨边缘共享的身份标识和威胁指标。这是跨 Edge 关联研判的核心数据源，支撑前端展示"同一主机多边缘感染"、"同一 IOC 多边缘触发"等关联叙事。

**关联信号类型**：

| signal_type | 来源路径 | 提取逻辑 | 示例值 |
|-------------|---------|---------|--------|
| shared_identity | event.identity.host_id | 主机标识跨边缘匹配 | host_id:workstation-7 |
| shared_identity | event.identity.asset_id | 资产标识跨边缘匹配 | asset_id:server-12 |
| shared_identity | event.identity.user_id | 用户标识跨边缘匹配 | user_id:admin |
| shared_ioc | event.lightweight_evidence.iocs[] | IOC 跨边缘匹配 | dns:bad.example |

**关联信号记录结构**：

```json
{
  "signal_type": "shared_identity",
  "signal_key": "host_id",
  "signal_value": "host_id:workstation-7",
  "edge_ids": ["edge1", "edge2"],
  "event_ids": ["event-501", "event-502"],
  "source_paths": ["event.identity.host_id"]
}
```

只有当同一信号值在 **两个及以上边缘节点** 出现时，才会被计入 `cross_edge_signals` 列表。单边缘信号不计入跨边缘统计，避免噪声干扰。

Sources: [storage.py](central-agent/app/storage.py#L277-L340), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L345-L374)

## 证据回拉与动作下发协作

复核闭环在信号不足时，会通过 `EdgeClient` 向边缘智能体请求补充证据，并下发增强观测动作。这是端云协作的核心场景，确保中心研判能够基于完整证据做出准确裁决。

**证据回拉请求**：

```
GET /api/v1/events/{event_id}/context?evidence_id={id}&level={level}
```

**证据级别枚举**：

| level | 说明 | 数据范围 |
|-------|------|---------|
| summary_plus | 概要增强版 | 流统计摘要 + 关键包特征 |
| evidence_plus | 证据增强版 | 关键证据片段 + 五元组扩展 |
| correlated_flows | 关联流集合 | 同会话/同主机的相关流记录 |
| raw_window | 原始窗口 | 时间窗口内的原始包数据（慎用） |

**动作下发请求**：

```
POST /api/v1/actions
{
  "action_type": "increase_observation",
  "case_id": "case-001",
  "event_id": "event-001"
}
```

**支持的动作类型**：

| action_type | 触发条件 | 语义 |
|-------------|---------|------|
| increase_observation | request_more_context 决策后 | 提升边缘对该事件的观测优先级 |
| track_entity | 置信度 ≥ 0.90 且支持追踪 | 对目标实体启动持续追踪 |

Sources: [review_loop.py](central-agent/app/review_loop.py#L225-L280), [edge_client.py](central-agent/app/edge_client.py#L27-L111), [api_specs.md](docs/references/api_specs.md#L326-L372)

## 存储层架构与数据表结构

案件查询与复核接口依赖 SQLite 持久化存储，通过 `ReportStore` 类封装数据库访问逻辑。存储层采用线程锁保护并发写入，并通过规范的 JSON 编解码确保结构化数据的一致性。

**核心数据表**：

| 表名 | 主键 | 说明 |
|------|------|------|
| cases | case_id | 案件主表，记录状态、优先级、裁决结果 |
| case_events | event_id | 案件事件关联表，记录事件归属 |
| case_timeline | timeline_id | 时间线表，追加写入生命周期事件 |
| corrections | record_id | 纠正记录表，追溯标签修正历史 |
| reports | report_id | 边缘报告归档表（旧契约保留） |

**索引设计**：

- `idx_reports_edge_reported_at`: 边缘报告时间倒序索引
- `idx_case_events_case_id`: 案件事件关联索引
- `idx_case_timeline_case_id`: 时间线查询索引
- `idx_corrections_created_at`: 纠正记录时间索引

Sources: [storage.py](central-agent/app/storage.py#L20-L109)

## 控制台代理适配模式

控制台后端通过 `central_client.py` 实现代理适配模式，将中心智能体的响应结构转换为前端消费的视图模型。代理层负责处理网络超时、协议适配和错误包装，确保前端与中心智能体之间的解耦。

**代理层核心职责**：

- 转换案件列表为前端展示格式
- 适配案件详情的关联摘要展示
- 包装复核响应为操作结果反馈
- 处理纠正记录的追溯视图

代理模式的详细实现参见 [中心客户端代理模式](30-zhong-xin-ke-hu-duan-dai-li-mo-shi) 页面。

Sources: [api_specs.md](docs/references/api_specs.md#L105-L128)

## 相关接口与扩展阅读

案件查询与复核接口是中心控制面 API 的核心组成部分，与以下接口形成协同工作流：

- **[单 Edge 分析与全网研判](24-dan-edge-fen-xi-yu-quan-wang-yan-pan)**: 基于案件数据触发深度分析
- **[Event Package 结构定义](25-event-package-jie-gou-ding-yi)**: 边缘上传事件的契约规范
- **[Retrieval Handle 与证据级别](26-retrieval-handle-yu-zheng-ju-ji-bie)**: 证据回拉的元数据机制
- **[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)**: 复核流程的业务逻辑详解
- **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**: 关联摘要的计算原理