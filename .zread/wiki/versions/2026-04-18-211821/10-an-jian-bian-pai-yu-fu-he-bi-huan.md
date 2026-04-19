中心智能体（Central Agent）通过 **案件编排与复核闭环** 对边缘智能体上报的安全事件进行深度研判、证据补强、标签校验与追踪决策。该闭环是端云协作架构中的关键决策层，负责将分散的边缘检测结果整合为可追溯、可审计、可反馈的威胁案件，同时通过动态证据回拉与 LLM 辅助分析实现对边缘判断的智能纠偏。

## 架构定位与核心职责

在三层架构中，复核闭环位于中心智能体的核心位置，承担以下职责：

**案件生命周期编排**：从事件接收、案件创建、证据补强、分析研判到最终裁决的完整状态机管理，确保每个案件都有明确的处置路径和审计轨迹。

**跨边缘关联信号整合**：通过 `build_correlation_summary` 聚合跨 Edge 的信号关联，为 LLM 分析提供全景视角，支持跨边缘威胁叙事构建。

**证据分级回拉机制**：根据边缘判断置信度和证据充分性动态决定是否请求更高层级的证据（如 `summary_plus`、`correlated_flows`），避免不必要的带宽消耗同时保证研判质量。

**标签纠偏与学习闭环**：当中心判断与边缘标签不一致时生成纠偏记录（Correction Record），为后续模型优化和规则调整提供标注数据。

**实体追踪决策**：对高置信度案件（≥0.9）自动下发追踪指令，触发边缘侧对目标实体的持续观察。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L1-L70), [central-agent/app/storage.py](central-agent/app/storage.py#L67-L115)

## 案件复核状态流转

```mermaid
stateDiagram-v2
    [*] --> EventIngested: Event Package 到达
    EventIngested --> CaseCreated: 首个事件创建案件
    CaseCreated --> Investigating: 案件进入研判
    
    Investigating --> ContextRequested: 证据不足/信号弱
    ContextRequested --> Investigating: 证据回拉完成
    
    Investigating --> LLMAnalysis: 证据充分
    LLMAnalysis --> ContextRequested: LLM 请求更多上下文
    LLMAnalysis --> Resolved: 分析完成
    
    Resolved --> CorrectionRecord: 标签不一致
    Resolved --> EntityTracking: 高置信度+可追踪实体
    Resolved --> [*]: 案件归档
    
    ContextRequested --> EdgeAction: 增强观察指令
    EdgeAction --> Investigating: 指令确认
```

状态流转遵循 **渐进式证据增强原则**：系统优先使用轻量证据进行初步研判，仅在必要时触发证据回拉，每次回拉都伴随明确的 `increase_observation` 动作指令，形成边缘侧的资源协调闭环。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L72-L134), [central-agent/tests/test_review_loop.py](central-agent/tests/test_review_loop.py#L55-L119)

## 核心数据模型

案件复核系统涉及五个核心实体，通过关系型存储实现完整追溯链：

| 实体 | 职责 | 关键字段 | 关联关系 |
|------|------|---------|---------|
| **Case** | 案件主记录，承载状态与最终裁决 | `case_id`, `status`, `priority`, `final_label`, `final_confidence` | 一对多关联 Event，包含 Timeline |
| **Event** | 单个边缘事件的完整快照 | `event_id`, `edge_id`, `flow_id`, `event_json` | 多对一关联 Case |
| **Timeline Entry** | 案件生命周期审计轨迹 | `entry_type`, `payload_json`, `created_at` | 追踪所有状态变更和动作 |
| **Correction Record** | 中心与边缘标签差异记录 | `edge_label`, `central_label`, `correction_reason` | 标注数据源 |
| **Report** | 边缘智能体的周期性情报汇总 | `report_id`, `edge_id`, `intel` | 独立归档通道 |

Sources: [central-agent/app/models.py](central-agent/app/models.py#L1-L200), [central-agent/app/storage.py](central-agent/app/storage.py#L46-L115)

## 证据充分性判断策略

复核闭环的核心决策逻辑在于判断何时需要请求更多证据。系统采用 **双重阈值策略**：

**边缘信号强度检测**：对边缘标签进行语义判断，若标签属于 `LOW_SIGNAL_LABELS` 集合（如 `unknown`、`uncertain`、`other`），则直接触发证据请求。这类标签表明边缘模型无法做出高置信度判断，需要中心侧补充上下文。

**轻量证据密度评估**：通过 `_is_evidence_thin` 方法量化证据充分性。系统遍历 `lightweight_evidence` 字典中的所有值，统计有效信号数量（列表/字典取长度，标量计数），若信号总数 < 2 则判定为证据薄弱。这种设计既避免了对复杂证据结构的硬编码依赖，又能在早期拦截低质量案件。

**重复请求防护**：`_context_request_is_pending` 方法通过 Timeline 回溯检测是否存在针对相同 `evidence_id` 的未完成请求，防止在网络延迟或异步处理场景下的重复触发。该检查会识别 Timeline 中最近的 `context_requested` 条目，并判断后续是否存在 `event_ingested`、`context_received` 或 `context_attached` 等表示证据补充完成的标记事件。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L238-L295), [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L182-L211)

## LLM 辅助分析流程

当证据充分性检查通过后，系统调用外部 LLM 服务进行深度分析。分析请求包含三个关键要素：

**作用域声明（Scope）**：固定为 `"case"`，指示 LLM 当前分析对象是完整案件而非单一事件。

**结构化问题（Question）**：标准化提问模板 "Review this case, confirm or correct the edge label, and summarize impact."，引导 LLM 聚焦于标签校验和影响评估。

**情报包（Intel Bundle）**：包含案件元数据、事件列表和跨边缘关联摘要，为 LLM 提供完整的上下文。关联摘要通过 `build_correlation_summary` 生成，包含跨 Edge ID 列表、信号计数和 Top 3 关联信号。

LLM 返回的分析结果经过 `_normalize_case_analysis` 标准化处理，确保关键字段（`final_label`、`confidence`、`reason`）始终有值。若 LLM 未返回有效值，系统会回退到边缘标签或默认值，保证鲁棒性。同时检测 `requires_more_context` 标志，允许 LLM 主动请求额外证据。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L135-L178), [central-agent/app/llm_client.py](central-agent/app/llm_client.py#L29-L99)

## 标签纠偏与学习反馈

当中心最终标签与边缘标签不一致时，系统生成纠偏记录（Correction Record），记录完整的决策上下文：

**对比字段**：`edge_label` vs `central_label`，`edge_confidence` vs `central_confidence`，形成明确的改进目标。

**证据快照**：保留 `initial_evidence_summary`（边缘上传的轻量证据）和 `retrieved_context_summary`（回拉的证据或 LLM 分析补充的上下文），为后续复盘提供完整信息。

**模型版本追踪**：记录 `model_versions`，标注参与决策的边缘模型和中心 LLM 模型版本，支持模型迭代效果评估。

纠偏记录通过 `insert_correction` 方法持久化到 `corrections` 表，默认 `review_status` 为 `"confirmed"`，表示该纠偏已通过中心复核确认。这些记录可作为后续监督学习或规则引擎优化的标注数据源。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L13-L34), [central-agent/app/storage.py](central-agent/app/storage.py#L106-L115)

## 实体追踪触发条件

对于高置信度案件，系统会尝试提取追踪实体并下发追踪指令。触发条件严格限定为：

**置信度阈值**：`analysis["confidence"] >= TRACK_ENTITY_CONFIDENCE_THRESHOLD`（0.9），避免误追踪导致的资源浪费。

**实体可提取性**：从 `flow_summary` 中按优先级尝试提取 `dst_ip`、`src_ip`、`dst_host`、`src_host`，确保追踪目标明确。

**边缘支持能力**：`retrieval_handle.supports_followup_tracking` 必须为 `True`，表示边缘侧具备持续观察能力。

追踪指令通过 `dispatch_action` 接口下发，`action_type` 为 `"track_entity"`，`payload` 包含提取的实体信息。该操作同样记录到 Timeline，形成完整的动作审计轨迹。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L196-L209), [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L311-L320)

## 边缘客户端代理模式

`EdgeClient` 封装了中心到边缘的通信协议，采用 **安全代理模式** 设计：

**身份验证**：所有请求必须携带有效 `edge_id`，并通过正则校验（`^[A-Za-z0-9_-]{1,128}$`），防止路径遍历等注入攻击。

**URL 映射**：通过环境变量 `EDGE_CONTEXT_URL_MAP` 配置 Edge ID 到 Base URL 的映射，支持动态拓扑发现和负载均衡。

**超时控制**：默认 10 秒超时（可配置），通过 `EDGE_CLIENT_TIMEOUT_SECONDS` 环境变量调整，避免边缘侧故障影响中心响应。

**协议约束**：`request_context` 使用 GET 请求查询参数传递 `evidence_id` 和 `level`；`dispatch_action` 使用 POST 请求 JSON Body 传递结构化指令。所有响应强制校验 JSON 格式，非 JSON 响应会被包装为标准错误码。

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L1-L148)

## Timeline 审计机制

每个案件的生命周期通过 Timeline 表完整记录，支持事后审计和问题排查：

| Entry Type | 触发时机 | Payload 关键字段 |
|-----------|---------|----------------|
| `event_ingested` | 新事件入库 | `edge_id`, `event_id`, `flow_id` |
| `context_requested` | 证据回拉请求 | `evidence_id`, `level`, `reason` |
| `context_received` | 证据回拉响应 | `response`（回拉结果） |
| `edge_action_dispatched` | 动作下发 | `action_type`, `event_id`, `response` |
| `case_reviewed` | 复核完成 | `decision`, `final_label`, `final_confidence` |

Timeline 通过 `append_timeline_entry` 方法追加，所有条目包含 `created_at` 时间戳（ISO 8601 UTC），确保时间顺序可追溯。该设计支持分布式环境下的因果一致性验证，是端云协作契约测试的关键依据。

Sources: [central-agent/app/storage.py](central-agent/app/storage.py#L498-L544), [central-agent/tests/test_review_loop.py](central-agent/tests/test_review_loop.py#L74-L106)

## 相关页面

- **[五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu)**：理解边缘侧如何生成初始事件包，为复核闭环提供输入
- **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)**：深入理解证据分级回拉协议和边缘动作执行流程
- **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**：了解关联摘要的构建算法和跨边缘威胁叙事逻辑
- **[事件聚合与威胁叙事](19-shi-jian-ju-he-yu-wei-xie-xu-shi)**：对比边缘侧事件聚合与中心侧案件编排的差异