本文档阐述探微系统中事件聚合与威胁叙事生成的核心机制，揭示边缘侧如何将海量威胁流压缩成可理解的威胁事件，以及中心侧如何将这些事件编织成完整的威胁故事。这一机制是系统从"检测告警"到"威胁理解"的关键跃迁点，确保安全分析师能够快速理解攻击全貌而非淹没在数千条孤立告警中。

## 架构定位：三层协作的叙事生产

事件聚合与威胁叙事横跨边缘智能体与中心智能体两个层次，遵循严格的职责边界。边缘侧负责本地威胁流的压缩聚合，产出结构化的威胁事件；中心侧负责跨边缘的事件关联与威胁故事构建，通过 LLM 分析生成可操作的威胁叙事。

```mermaid
flowchart TD
    subgraph Edge["边缘智能体"]
        A1["威胁流集合<br/>threats[]"] --> A2["事件聚合器<br/>aggregate_incidents()"]
        A2 --> A3["事件列表<br/>incidents[]"]
        A3 --> A4["报告映射器<br/>build_edge_report_payload()"]
        A4 --> A5["事件包<br/>Event Package"]
        A6["证据缓存<br/>EvidenceCache"] -.->|"Retrieval Handle"| A5
    end
    
    subgraph Central["中心智能体"]
        B1["事件包接收<br/>create_event()"] --> B2["案件编排<br/>case_id 关联"]
        B2 --> B3["关联信号提取<br/>build_correlation_summary()"]
        B3 --> B4["LLM威胁叙事<br/>analyze()"]
        B4 --> B5["复核决策<br/>confirm/correct/request_more_context"]
        B5 --> B6["案件时间线<br/>case_timeline"]
        B5 -->|"需要补证"| B7["证据回拉<br/>request_context()"]
        B7 -.->|"跨边缘请求"| A6
    end
    
    A5 -->|"POST /api/v1/events"| B1
    B7 -.->|"GET /api/v1/events/{id}/context"| A6
```

Sources: [architecture.md](docs/design-docs/architecture.md#L109-L136), [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L1-L111)

## 事件聚合机制：威胁流的语义压缩

事件聚合器是边缘侧的语义压缩引擎，其核心职责是将检测管道产出的多条威胁流合并成少量具有语义完整性的威胁事件。这一设计源于实战需求：一次攻击行为往往产生数百条流记录，逐条展示会让分析师陷入告警疲劳。

### 聚合键策略

聚合器采用三元组聚合键 `(final_label, dst_ip, dst_port)`，这一选择平衡了语义相关性与区分度。相同攻击类型、相同目标端口、相同受害主机的威胁流被视为同一攻击事件的不同表现维度。源 IP 不纳入聚合键的设计决策，源于对横向移动攻击的考量——多源 IP 指向同一目标的攻击更可能是协同攻击而非孤立事件。

| 聚合维度 | 包含理由 | 排除理由 |
|---------|---------|---------|
| `final_label` | 攻击类型语义一致性 | - |
| `dst_ip` | 受害主机指向同一目标 | - |
| `dst_port` | 攻击入口点一致性 | - |
| `src_ip` | - | 横向移动场景需保留多源特征 |

聚合后的每个事件携带完整的溯源链 `supporting_threat_ids`，确保分析师可从事件回溯到原始威胁流，满足取证合规要求。

Sources: [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L15-L51), [test_incident_aggregator.py](edge-agent/tests/test_incident_aggregator.py#L14-L54)

### 事件结构与风险等级推导

每个聚合事件包含八个核心字段，构成威胁叙事的骨架：

```python
# 事件结构示意
{
    "incident_id": "incident-a3f2c1d8",  # MD5 短哈希，保证幂等性
    "headline": "Exploit activity toward 10.0.0.10:445",  # 人类可读标题
    "final_label": "Exploit",
    "risk_level": "high",  # 根据标签和数量推导
    "supporting_threat_count": 3,
    "supporting_threat_ids": ["threat-001", "threat-002", "threat-003"],
    "top_evidence_signals": ["dst_port_445", "smb_protocol", "lateral_movement"],
    "primary_five_tuples": [...]  # 前 3 条代表性流的五元组
}
```

风险等级推导遵循双因子规则：高危标签或累积数量达到阈值。这一设计既避免单流误报触发高优先级告警，又确保持续性攻击获得应有的关注。

Sources: [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L53-L100), [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L103-L110)

### 证据信号收集与事件排序

聚合器从所有合并威胁流中提取证据信号，去重后保留前五条作为 `top_evidence_signals`。这一设计确保事件携带足够的技术线索，供中心侧 LLM 叙事生成使用。

事件排序按 `supporting_threat_count` 降序排列，确保影响面最广的事件优先展示。测试用例验证了这一行为：即使高危标签事件只有 1 条支持流，也会排在 3 条 Scan 事件之后——攻击数量在展示优先级中占主导权重。

Sources: [incident_aggregator.py](edge-agent/app/incident_aggregator.py#L57-L98), [test_incident_aggregator.py](edge-agent/tests/test_incident_aggregator.py#L165-L188)

## 报告映射：事件包契约构建

报告映射器将检测结果转换为符合端云契约的 Event Package 结构。这一映射过程涉及两个核心函数：`build_edge_report_payload` 用于批量报告归档，`build_event_package` 用于单事件上报。

### 报告Payload映射

批量报告Payload将多个威胁和事件整合为一个完整的边缘报告，包含威胁列表映射、事件列表映射、统计指标和约束参数。威胁映射时，系统会根据置信度阈值计算严重程度等级（confidence ≥ 0.9 为 high，≥ 0.7 为 medium）。

| 映射源字段 | 映射目标字段 | 转换逻辑 |
|-----------|-------------|---------|
| `classification.primary_label` | `title` | 直接映射 |
| `classification.confidence` | `confidence` | 浮点数转换 |
| `classification.secondary_label` | `category` | 回退到 primary_label |
| `threat.id` | `threat_id` | 直接映射 |

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L50-L148)

### 事件包结构

单事件上报的 Event Package 是边缘到中心的当前主契约，其结构设计遵循隐私红线与带宽约束：

```python
{
    "edge_id": "edge-node-01",
    "event_id": "event-uuid",
    "flow_id": "flow-uuid",
    "session_id": "session-uuid",
    "source": "edge-agent",
    "reported_at": "2026-04-14T10:00:00Z",
    "event": {
        "identity": {...},
        "flow_summary": {...},
        "edge_assessment": {...},
        "lightweight_evidence": {...},
        "local_context": {...},
        "retrieval_handle": {...}
    }
}
```

`lightweight_evidence` 字段仅包含脱敏后的关键 token、协议异常摘要和行为摘要，严禁包含原始 payload 或完整十六进制内容。这一约束确保中心侧获得足够的分析线索，同时不触碰隐私红线。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L151-L228), [architecture.md](docs/design-docs/architecture.md#L161-L183)

## 证据缓存：四级回拉能力

证据缓存为事件提供按需取证能力，实现从"轻量上报"到"深度取证"的渐进式信息揭示。缓存支持四个证据粒度级别，每个级别揭示更多信息：

```mermaid
flowchart LR
    subgraph Levels["证据级别金字塔"]
        L1["summary_plus<br/>基础摘要"]
        L2["evidence_plus<br/>添加分类证据"]
        L3["correlated_flows<br/>添加关联流"]
        L4["raw_window<br/>添加原始窗口"]
    end
    L1 --> L2 --> L3 --> L4
    
    subgraph Cache["缓存机制"]
        C1["put()<br/>写入四级证据"] --> C2["TTL 管理<br/>默认 900 秒"]
        C2 --> C3["自动淘汰<br/>过期清理"]
    end
```

| 级别 | 包含内容 | 适用场景 |
|-----|---------|---------|
| `summary_plus` | 流摘要 + SVM 分数 + LLM 标签 | 初步研判 |
| `evidence_plus` | 添加五元组证据 + 分类详情 | 深度分析 |
| `correlated_flows` | 添加关联流列表 | 攻击链分析 |
| `raw_window` | 添加原始时间窗口数据 | 完整取证 |

缓存默认 TTL 为 900 秒，平衡取证时效性与存储压力。Retrieval Handle 中的 `available_levels` 字段告知中心侧该事件支持哪些证据级别，避免无效请求。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81), [architecture.md](docs/design-docs/architecture.md#L192-L209)

## 跨边缘关联信号分析

中心侧的核心价值在于跨边缘的威胁关联能力。`build_correlation_summary` 方法从多个事件中提取共享信号，构建跨边缘攻击的证据链。

### 信号收集策略

关联分析聚焦两类信号：共享身份信号和共享 IOC 信号。身份信号包括 `host_id`、`asset_id`、`user_id`，IOC 信号来自轻量证据中的威胁指标列表。只有跨越两个以上 Edge 的信号才被标记为 `cross_edge_signal`。

```python
# 跨边缘信号结构示例
{
    "signal_type": "shared_identity",
    "signal_key": "host_id",
    "signal_value": "host_id:workstation-7",
    "edge_ids": ["edge1", "edge2"],
    "event_ids": ["event-501", "event-502"],
    "source_paths": ["event.identity.host_id"]
}
```

时间窗口计算精确到秒级，通过 ISO 时间戳解析计算首末事件间隔。这一指标帮助分析师判断攻击的时间跨度与节奏。

Sources: [storage.py](central-agent/app/storage.py#L277-L340), [storage.py](central-agent/app/storage.py#L368-L404)

### 关联摘要结构

完整的关联摘要包含六个维度：事件计数、Edge 计数、标签分布、跨边缘信号列表、跨边缘信号总数和时间窗口。这一结构直接供给 LLM 分析使用，确保威胁叙事生成时有充分的关联依据。

| 摘要字段 | 数据类型 | 语义说明 |
|---------|---------|---------|
| `event_count` | int | 案件关联事件总数 |
| `edge_count` | int | 涉及边缘节点数量 |
| `label_counts` | dict | 各标签出现频率 |
| `cross_edge_signal_count` | int | 跨边缘信号总数 |
| `cross_edge_signals[]` | list | 前 N 条跨边缘信号详情 |
| `time_window` | dict | 首末事件时间跨度 |

Sources: [storage.py](central-agent/app/storage.py#L330-L340), [api_specs.md](docs/references/api_specs.md#L166-L198)

## 威胁叙事生成：LLM 案件分析

威胁叙事是案件复核的核心产出，通过 LLM 分析将结构化威胁数据转化为人类可理解的攻击故事。

### LLM 分析流程

Review Loop 在案件复核时调用外部 LLM 服务，传入案件数据、事件列表和关联摘要三个核心输入。系统 Prompt 明确界定 LLM 角色：仅接收结构化情报，不假设访问原始 payload，输出严格 JSON 格式。

```python
# LLM 分析调用示意
await llm_client.analyze(
    scope="case",
    question="Review this case, confirm or correct the edge label, and summarize impact.",
    intel_bundle={
        "case": case,
        "events": [event.get("event", {}) for event in events],
        "correlation": correlation,
    },
)
```

LLM 输出包含四个关键字段：`summary`（叙事摘要）、`findings`（发现列表）、`recommended_actions`（建议动作）、`confidence_notes`（置信度说明）。系统对非标准输出提供兜底解析，确保即使 LLM 输出格式异常也能产出基本叙事。

Sources: [llm_client.py](central-agent/app/llm_client.py#L22-L95), [review_loop.py](central-agent/app/review_loop.py#L122-L136)

### 复核决策分支

案件复核产生三种决策：`confirm`（确认边缘标签）、`correct`（纠正边缘标签）、`request_more_context`（请求补充证据）。决策逻辑优先检查证据厚度，若轻量证据信号少于两条，则触发证据回拉。

```mermaid
flowchart TD
    A["案件复核启动"] --> B{"边缘标签是否<br/>低信号类型?"}
    B -->|"是 (unknown/other)"| C["触发证据回拉"]
    B -->|"否"| D{"轻量证据<br/>是否充足?"}
    D -->|"信号 < 2"| C
    D -->|"信号 ≥ 2"| E["调用 LLM 分析"]
    E --> F{"LLM 是否要求<br/>补充证据?"}
    F -->|"是"| C
    F -->|"否"| G{"中心标签与<br/>边缘标签是否一致?"}
    G -->|"一致"| H["决策: confirm"]
    G -->|"不一致"| I["决策: correct<br/>写入 correction record"]
    C --> J["决策: request_more_context<br/>下发 increase_observation 动作"]
```

纠正决策时系统写入 Correction Record，记录边缘标签、中心标签、纠正理由和初始证据摘要。这一记录为后续模型训练提供纠偏数据，形成"检测-复核-纠偏-训练"的闭环。

Sources: [review_loop.py](central-agent/app/review_loop.py#L56-L200), [review_loop.py](central-agent/app/review_loop.py#L384-L433)

## 证据回拉与动作下发

当案件需要补充证据时，中心侧通过 Retrieval Handle 向边缘侧发起证据回拉请求，并同步下发观察增强动作。

### 回拉请求防重机制

系统实现 `_context_request_is_pending` 方法防止重复回拉请求。该方法检查案件时间线，若最新请求后无新事件摄入或证据接收，则判定请求仍在等待。这一机制避免带宽浪费和边缘压力。

```python
# 防重逻辑核心
for entry in timeline[latest_matching_request_index + 1:]:
    if entry["entry_type"] in {"event_ingested", "context_received", "context_attached"}:
        return False  # 有新进展，可重新请求
return True  # 无新进展，请求待处理
```

回拉成功后，系统记录 `context_requested` 时间线条目，包含回拉原因、Edge ID、事件 ID、证据 ID 和响应内容。

Sources: [review_loop.py](central-agent/app/review_loop.py#L225-L253), [review_loop.py](central-agent/app/review_loop.py#L293-L348)

### 边缘动作下发

证据回拉同时触发 `increase_observation` 动作下发，通知边缘侧增强对该目标的监控。若复核后置信度达到 0.9 且存在追踪实体，系统还会下发 `track_entity` 动作，启动持续性目标追踪。

动作下发记录到 `edge_action_dispatched` 时间线条目，包含动作类型、Edge ID、事件 ID 和响应状态。这一时间线成为案件审计的核心依据。

Sources: [review_loop.py](central-agent/app/review_loop.py#L255-L280), [review_loop.py](central-agent/app/review_loop.py#L181-L192)

## 案件时间线构建

案件时间线是威胁叙事的时间维度骨架，记录案件从摄入到结案的完整演进过程。

| 时间线条目类型 | 触发时机 | Payload 关键字段 |
|--------------|---------|-----------------|
| `event_ingested` | 事件摄入 | event_id, edge_id |
| `context_requested` | 证据回拉请求 | evidence_id, level, reason |
| `edge_action_dispatched` | 动作下发 | action_type, response |
| `case_reviewed` | 复核完成 | decision, final_label, reason |

时间线条目按 `created_at` 降序存储，支持案件详情视图展示完整的威胁演进历程。这一设计确保每个决策都有时间戳背书，满足审计合规要求。

Sources: [review_loop.py](central-agent/app/review_loop.py#L166-L176), [storage.py](central-agent/app/storage.py#L70-L78)

## 与其他组件的关联

事件聚合与威胁叙事与多个上下游组件形成协作关系：

- **[五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu)**：事件聚合接收检测管道产出的威胁列表作为输入
- **[结构化分类契约设计](17-jie-gou-hua-fen-lei-qi-yue-she-ji)**：聚合键依赖分类契约产出的 `final_label`
- **[守卫纠偏规则引擎](18-shou-wei-jiu-pian-gui-ze-yin-qing)**：纠偏规则影响事件风险等级推导
- **[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)**：威胁叙事直接输入案件复核流程
- **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**：关联摘要为叙事生成提供跨边缘证据
- **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)**：证据回拉支持叙事补证
- **[Event Package 结构定义](25-event-package-jie-gou-ding-yi)**：事件包承载聚合后的威胁事件
- **[Retrieval Handle 与证据级别](26-retrieval-handle-yu-zheng-ju-ji-bie)**：证据缓存支撑按需回拉

## 阅读建议

理解事件聚合与威胁叙事后，建议按以下顺序深入阅读：

1. **[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)**：理解威胁叙事如何驱动案件处理流程
2. **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**：深入跨边缘威胁检测技术
3. **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)**：掌握端云协作的取证流程
4. **[共享分类模型服务](20-gong-xiang-fen-lei-mo-xing-fu-wu)**：了解 LLM 分类推理的部署架构