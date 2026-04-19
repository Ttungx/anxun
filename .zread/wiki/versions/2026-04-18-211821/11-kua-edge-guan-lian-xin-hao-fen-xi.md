跨 Edge 关联信号分析是中心智能体的核心能力之一，负责从多个边缘节点上报的事件中识别共享身份标识、威胁指标等关键信号，构建跨节点的威胁关联图谱。该机制将分散在各个 Edge 的孤立事件通过身份、IOC、行为模式等维度进行聚合，形成全网视角的案件研判依据，支撑"由点到面"的安全态势理解。

## 架构定位与数据流

跨 Edge 关联信号分析位于中心智能体的案件编排与复核闭环的下游，在事件入库后自动触发信号提取与关联构建。当边缘智能体通过 `POST /api/v1/events` 接口向中心上报事件时，`ReportStore.insert_event()` 方法会自动将事件追加到案件或创建新案件，并通过 `build_correlation_summary()` 方法实时计算跨 Edge 关联信号。这些关联信息随后被 `ReviewLoop.review_case()` 方法使用，影响 LLM 分析的问题构建和审查范围判定。

```mermaid
flowchart TB
    subgraph Edge["边缘智能体 (Edge Agent)"]
        E1[Edge-1<br/>检测事件]
        E2[Edge-2<br/>检测事件]
        E3[Edge-3<br/>检测事件]
    end
    
    subgraph Central["中心智能体 (Central Agent)"]
        API[事件入库 API<br/>/api/v1/events]
        
        subgraph Store["存储层 (ReportStore)"]
            Insert[insert_event<br/>事件入库]
            Build[build_correlation_summary<br/>关联信号构建]
            Case[(案件数据库<br/>cases + case_events)]
        end
        
        subgraph Loop["审查循环 (ReviewLoop)"]
            Review[review_case<br/>案件审查]
            Context[_build_review_context<br/>构建审查上下文]
            LLM[LLM 分析<br/>跨 Edge 研判]
        end
    end
    
    E1 -->|上报事件| API
    E2 -->|上报事件| API
    E3 -->|上报事件| API
    
    API --> Insert
    Insert --> Case
    Insert -.->|触发关联| Build
    Case --> Build
    Build -->|correlation_summary| Context
    Case --> Review
    Context --> Review
    Review --> LLM
    LLM -->|最终决策| Case
    
    style Build fill:#e1f5ff
    style Context fill:#e1f5ff
    style LLM fill:#fff4e6
```

Sources: [central_reporter.py](edge-agent/app/central_reporter.py#L36-L70), [main.py](central-agent/app/main.py#L113-L131), [storage.py](central-agent/app/storage.py#L241-L289), [review_loop.py](central-agent/app/review_loop.py#L61-L96)

## 关联信号类型体系

中心智能体通过结构化的信号提取机制，从事件的 `identity` 和 `lightweight_evidence` 字段中识别跨 Edge 共享的关键要素。每种信号类型代表不同的关联维度，共同支撑全网威胁态势的关联分析。

| 信号类型 | 提取源字段 | 关联维度 | 典型场景 |
|---------|----------|---------|---------|
| **shared_identity** | `event.identity.host_id`<br/>`event.identity.asset_id`<br/>`event.identity.user_id` | 主机/资产/用户身份 | 同一受感染主机在多个网络边界出现异常行为 |
| **shared_ioc** | `event.lightweight_evidence.iocs[]` | 威胁指标 | 多个 Edge 观测到相同的恶意域名、IP、哈希值 |
| **time_window** | `reported_at` 时间戳 | 时间关联 | 短时间内多节点出现协同攻击特征 |

信号提取算法采用三元组 `(signal_type, signal_key, signal_value)` 作为缓存键，通过集合去重确保同一信号在不同 Edge 上仅被记录一次，同时在 `edge_ids`、`event_ids`、`source_paths` 字段中记录所有出现位置。只有当某个信号在 **两个或以上 Edge 节点** 出现时，才会被纳入 `cross_edge_signals` 列表，这确保了关联信号的跨节点性质。

Sources: [storage.py](central-agent/app/storage.py#L291-L344), [models.py](central-agent/app/models.py#L85-L108)

## 关联信号构建算法

`build_correlation_summary()` 方法是跨 Edge 关联信号分析的核心实现，采用单次遍历、增量聚合的算法策略，在 O(n) 时间复杂度内完成对案件下所有事件的信号提取与关联构建。

```mermaid
flowchart TD
    Start([开始构建关联摘要]) --> Load[加载案件所有事件<br/>list_case_events]
    Load --> Init[初始化信号映射表<br/>signal_map]
    
    Init --> Traverse[遍历每个事件]
    Traverse --> ExtractID[提取身份标识<br/>host_id/asset_id/user_id]
    ExtractID --> AddID[添加到信号映射<br/>signal_type=shared_identity]
    
    AddID --> ExtractIOC[提取 IOC 列表<br/>lightweight_evidence.iocs]
    ExtractIOC --> TraverseIOC{遍历每个 IOC}
    TraverseIOC --> AddIOC[添加到信号映射<br/>signal_type=shared_ioc]
    AddIOC --> TraverseIOC
    
    TraverseIOC -->|完成| NextEvent{还有事件?}
    NextEvent -->|是| Traverse
    NextEvent -->|否| Filter[筛选跨 Edge 信号<br/>edge_ids >= 2]
    
    Filter --> Sort[按信号类型和值排序]
    Sort --> BuildTime[构建时间窗口<br/>window_seconds]
    BuildTime --> Return([返回关联摘要<br/>correlation_summary])
    
    style Filter fill:#e1f5ff
    style Sort fill:#e1f5ff
```

算法的核心数据结构 `signal_map` 使用字典存储信号映射，其键为三元组 `(signal_type, signal_key, signal_value)`，值为包含 `edge_ids`、`event_ids`、`source_paths` 集合的字典。这种设计使得算法能够在单次遍历中同时完成信号提取和跨节点关联，避免了多次查询数据库的性能开销。时间窗口计算通过解析 ISO 8601 时间戳，计算首尾事件的秒数差值，为研判提供时间维度的参考信息。

Sources: [storage.py](central-agent/app/storage.py#L291-L371)

## 审查循环中的关联应用

`ReviewLoop.review_case()` 方法在案件审查过程中调用关联信号摘要，根据跨 Edge 信号的存在性和强度动态调整审查策略。当 `build_correlation_summary()` 返回的 `cross_edge_signal_count > 0` 时，审查范围会被标记为 `cross_edge`，提示 LLM 需要进行全网视角的综合研判。

审查上下文的构建通过 `_build_review_context()` 方法完成，该方法从关联摘要中提取关键信息，生成包含审查范围、关联节点列表、信号数量和 Top 3 关键信号的上下文对象。这个上下文对象会被传递给 LLM 分析接口，影响问题构建和推理过程。当跨 Edge 信号存在时，LLM 会收到包含 `correlation` 字段的 `intel_bundle`，其中包含完整的 `cross_edge_signals` 列表和统计信息。

审查范围的判定逻辑为：当 `len(edge_ids) >= 2` 或 `cross_edge_signals` 非空时，审查范围标记为 `cross_edge`，否则为 `single_edge`。这个标记会被记录到案件时间线中，为后续的审计和分析提供依据。同时，Top 3 关键信号会被提取并包含在审查上下文中，帮助安全分析师快速定位关联的核心要素。

Sources: [review_loop.py](central-agent/app/review_loop.py#L202-L224), [review_loop.py](central-agent/app/review_loop.py#L61-L128)

## 典型关联场景解析

### 共享主机身份的跨 Edge 检测

当同一台主机 `workstation-7` 在 Edge-1 和 Edge-2 两个网络边界分别触发异常事件时，中心智能体通过提取 `event.identity.host_id` 字段，识别出共享身份信号。测试用例展示了两个事件在 4 分钟内分别上报，共享相同的 `host_id:workstation-7` 标识，触发跨 Edge 关联。

```python
# Edge-1 事件
first["event"]["identity"]["host_id"] = "workstation-7"
first["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]

# Edge-2 事件（同一案件）
second["event"]["identity"]["host_id"] = "workstation-7"
second["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]
```

关联摘要生成的结果包含两个跨 Edge 信号：`shared_identity:host_id:workstation-7` 和 `shared_ioc:dns:bad.example`，时间窗口为 240 秒。这种关联模式典型地反映了受感染主机在不同网络区域的横向移动行为，为安全分析师提供了全网视角的威胁追踪依据。

Sources: [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L342-L369)

### IOC 跨节点复现的协同攻击识别

当多个 Edge 节点观测到相同的威胁指标（如恶意域名 `dns:bad.example`）时，即使主机身份不同，也能通过 IOC 共享建立跨节点关联。这种场景常见于分布式僵尸网络或水坑攻击，攻击者使用相同的基础设施针对不同目标发起攻击。

关联信号的数据结构包含完整的溯源信息：

```json
{
  "signal_type": "shared_ioc",
  "signal_key": "ioc",
  "signal_value": "dns:bad.example",
  "edge_ids": ["edge-a", "edge-b"],
  "event_ids": ["event-001", "event-002"],
  "source_paths": ["event.lightweight_evidence.iocs[]"]
}
```

`source_paths` 字段记录了信号在事件包中的提取路径，便于后续的溯源分析和上下文回拉操作。当安全分析师需要深入了解某个关联信号时，可以通过 `edge_id` 和 `event_id` 定位到具体的事件，并通过 `source_path` 快速定位到原始证据字段。

Sources: [test_review_loop.py](central-agent/tests/test_review_loop.py#L117-L130)

## API 层面的关联暴露

案件详情 API `GET /api/v1/cases/{case_id}` 在响应中直接包含 `correlation_summary` 字段，向控制台和上层应用暴露完整的关联信息。响应结构包含以下关键字段：

| 字段名 | 类型 | 说明 |
|-------|------|------|
| `case_id` | string | 案件标识 |
| `event_count` | integer | 案件包含的事件总数 |
| `edge_count` | integer | 涉及的 Edge 节点数量 |
| `edge_ids` | array[string] | 排序后的 Edge 标识列表 |
| `label_counts` | object | Edge 标签统计 `{label: count}` |
| `cross_edge_signal_count` | integer | 跨 Edge 信号数量 |
| `cross_edge_signals` | array | 跨 Edge 信号列表 |
| `time_window` | object | 时间窗口信息 |

控制台前端可以通过这些信息构建跨 Edge 的威胁图谱可视化，展示不同节点间的关联关系。同时，审查接口 `POST /api/v1/cases/{case_id}/review` 的响应中包含 `context` 字段，其中包含 `review_scope`（`cross_edge` 或 `single_edge`）和 `top_signals` 快照，帮助安全分析师快速理解案件的跨节点性质。

Sources: [main.py](central-agent/app/main.py#L169-L186), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L371-L389)

## 存储层实现细节

关联信号的构建完全在内存中完成，不依赖额外的数据库索引或预计算表。这种设计选择基于以下考虑：一是案件下的事件数量通常在数十到数百级别，单次遍历的性能开销可接受；二是避免了复杂的增量更新逻辑，确保关联信息始终与原始事件数据保持一致。

`ReportStore` 类通过 SQLite 的 `case_events` 表存储事件数据，使用 `case_id` 作为分区键。查询案件事件时，通过 `ORDER BY reported_at ASC, received_at ASC, event_id ASC` 确保事件的时间顺序，使得时间窗口计算能够正确反映事件的实际发生序列。索引 `idx_case_events_case_id` 优化了按案件查询事件的性能，而 `idx_reports_edge_reported_at` 则优化了按 Edge 查询报告的性能，这两个索引共同支撑了关联信号构建的高效执行。

Sources: [storage.py](central-agent/app/storage.py#L44-L72), [storage.py](central-agent/app/storage.py#L291-L382)

## 后续阅读建议

跨 Edge 关联信号分析为案件研判提供了全网视角的证据支撑，建议继续阅读以下文档以理解完整的端云协作机制：

- **[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)** - 了解关联信号如何影响 LLM 审查决策
- **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)** - 深入理解跨 Edge 场景下的上下文回拉和动作执行
- **[单 Edge 分析与全网研判](24-dan-edge-fen-xi-yu-quan-wang-yan-pan)** - 探索 API 层面的单节点和全网分析能力