---
name: edge-central-agent-collaboration-design
description: 除非人类强调执行改设计文档，否则不用理会该文档。定义 edge-agent 与 central-agent 的分层 agent 协作、案件 loop、补证协议与纠错沉淀
type: project
status: active
updated_at: 2026-04-12
reason_active: 当前仓库仍以“结构化结果上报 + 中心单次分析”为主，尚未落地案件型协作闭环
---

# Edge Central Agent Collaboration Design

## Goal

将当前 `edge-agent -> central-agent` 的“结构化结果上报”模式升级为“案件工作单协作”模式，使系统具备真正的分层 agent 能力：

- `edge-agent` 负责前线感知、初判、证据摘要和受控补证
- `central-agent` 负责持续案件研判、纠错、置信度评估、跨 edge 关联和调度
- 端云之间继续坚持默认不上送原始 `pcap/payload`，仅在受控条件下按需回拉小窗口证据
- 当前阶段先落地纠错数据沉淀和训练预留接口，不执行模型训练或微调流水线

## Context

当前仓库的协作边界是：

`console -> edge-agent -> svm-filter-service / llm-service`

`console -> central-agent`

`edge-agent -> central-agent   (仅上报结构化情报，不上传原始证据)`

这个边界足以支撑：

- 边缘侧五阶段检测闭环
- 中心侧归档、单 Edge 分析和人工触发的全网分析

但它不足以支撑新的目标：

- central 复核并纠正 edge 标签
- central 给出置信度和理由
- central 识别并沉淀 edge 误判样本
- central 做跨事件、跨时间、跨 edge 的持续调查
- central 作为上层 agent 对 edge 发起补证和局部调度

根因不在于“中心侧使用本地 LLM 还是外部 API”，而在于当前上报对象更像“告警记录”，而不是“可继续侦办的案件工作单”。外部 API 仅是开发阶段的算力替代，不改变目标架构仍以“完全本地化推理”为准。

## Non-Goals

当前设计不包含以下执行范围：

- 训练、微调、重训流水线的实际落地
- 自动模型发布、灰度和回滚编排
- 默认上传完整原始流量或长期保存大体量原始证据
- 让 `central-agent` 直接介入 `edge-agent` 的实时检测主链

这些能力只在接口和数据结构上预留，不进入当前实现交付范围。

## Recommended Approach

采用“分层证据协作”方案：

1. `edge-agent` 默认上报轻量 `event package`
2. `central-agent` 将事件转为案件并进入持续 `agent loop`
3. 若证据不足，central 按需向 edge 回拉更多上下文
4. central 在多轮补证后给出最终结论、置信度、理由和影响范围
5. central 将 `edge 初判` 与 `central 终判` 的差异沉淀为纠错记录
6. 系统为未来训练预留样本导出和模型版本接口，但不执行训练

该方案的核心原则是：

- `edge-agent` 负责压缩原始世界，但不能把信息压缩到只剩标签
- `central-agent` 负责持续调查和编排，而不是单次 completion
- 默认轻上报，按需深取证，继续守住带宽压降目标

## Agent Responsibilities

### Edge Agent

`edge-agent` 从“检测器”升级为“检测器 + 证据管家 + 执行端”。

职责包括：

- 持续接收和重组流量，保持现有五阶段检测主链
- 对命中流量给出第一版标签、分数和证据摘要
- 生成 `event package`，而不是上传裸标签
- 保留短期分级证据缓存，供 central 按需回拉
- 接收并执行 central 下发的补证或局部监控动作
- 接收 central 的最终纠错结果并回写本地记录

### Central Agent

`central-agent` 从“中心分析 API”升级为“案件编排器 + 推理循环器 + 调度器”。

职责包括：

- 持续接收 `event package` 并建立案件
- 复核 edge 判断，必要时纠正标签
- 产出置信度、理由、影响范围和涉及的 `edge_id`
- 根据证据充分性决定是否回拉更多上下文
- 对跨时间、跨案件、跨 edge 事件做关联分析
- 对 edge 下发补证、扩大观察窗口、定向追踪等动作
- 沉淀纠错记录，为后续训练提供事实基础

## Event Package Contract

`edge -> central` 的默认上报对象定义为 `event package`。它不是最终裁决，而是一个“待审工作单 + 初步证据 + 回拉句柄”。

### Identity

- `event_id`
- `edge_id`
- `flow_id`
- `session_id`
- `case_hint`（可选，用于 edge 侧预聚合或重复命中提示）

### Flow Summary

- `src_ip`
- `src_port`
- `dst_ip`
- `dst_port`
- `protocol`
- `direction`
- `started_at`
- `ended_at`
- `duration_ms`
- `packet_count`
- `byte_count`

### Edge Assessment

- `edge_label`
- `edge_confidence`
- `svm_score`
- `llm_label`
- `llm_confidence`（如可用）
- `rule_hits`
- `feature_summary`
- `model_versions`

### Lightweight Evidence

- `key_tokens`
- `protocol_anomalies`
- `behavior_summary`
- `sanitized_snippets`
- `statistical_features`

### Local Context

- `similar_event_count`
- `source_burst_score`
- `destination_burst_score`
- `is_first_seen`
- `impacted_host_count`
- `recent_neighbor_events`

### Retrieval Handle

- `evidence_id`
- `cache_ttl_seconds`
- `available_levels`
- `max_raw_window_seconds`
- `supports_correlated_flows`
- `supports_followup_tracking`

### Contract Rules

- 默认不上传完整 `pcap/payload`
- 允许极小受控原始窗口仅通过回拉接口获取
- 所有补证都必须带 `event_id` 或 `case_id`
- 所有字段都要附带时间戳和模型版本，便于追责与复盘

## Central Agent Loop

`central-agent` 必须按案件运行持续 loop，而不是“收到即分析完毕”的无状态接口。

### Ingest Loop

- 接收 `event package`
- 去重、归一化、优先级排序
- 依据 `flow_id`、实体关系、时间窗将事件挂入案件

### Triage Loop

- 快速判定当前案件属于：
  - `confirm`
  - `correct`
  - `request_more_context`
  - `correlate`
- 先决定下一步行动，再决定是否进入深度分析

### Investigation Loop

- 视需要调用 edge 补证接口
- 查询历史案件和全局模式
- 聚合同源、同目标、同时窗或跨 edge 的相关事件
- 根据新证据更新假设，允许推翻前一轮判断

### Resolution Loop

- 产出最终标签和 `central_confidence`
- 解释纠错或确认的理由
- 评估影响范围和受影响 `edge`
- 决定是否下发后续动作
- 写入案件时间线和纠错事实库

## Central Memory Model

central 需要三层记忆：

- `working memory`
  - 当前案件最近几轮证据、假设、工具调用结果
- `case memory`
  - 单个案件的完整时间线，包括多轮补证和最终裁决
- `global memory`
  - 跨案件、跨 edge 的长期模式，如重复攻击源、常见误判模式、热点 edge

## Edge Agent Loop

`edge-agent` 保持轻量执行型 loop，不承担最终全局裁决。

### Sense

- 持续接收和重组流量
- 执行当前五阶段检测主链

### Assess

- 输出第一版标签和分数
- 组织证据摘要
- 生成 `event package`

### Cache

- 保留短期分级缓存：
  - 低成本统计缓存
  - 摘要级证据缓存
  - 受控原始窗口缓存
- 为每类缓存设置 TTL 和最大占用

### Act

- 接收 central 动作
- 执行补证、扩大窗口、定向追踪、加强观察
- 将执行结果回传 central，继续推动案件 loop

## Context Retrieval API

central 回拉上下文不应采用“直接拉更多原始流量”的单一模式，而应分级拉取：

1. `summary_plus`
   - 更长统计窗口
   - 更多相似事件
   - 更多元数据
2. `evidence_plus`
   - 更多 token、异常字段、脱敏片段
3. `correlated_flows`
   - 同源、同目标、同时段的关联流摘要
4. `raw_window`
   - 严格受控的小窗口原始证据

设计要求：

- 主检测链和回拉链严格分离
- 补证请求异步执行，不能阻塞 edge 实时检测
- 每次回拉都要有审计记录和时间界限

## Case Model And State Machine

系统引入显式 `case` 概念，避免每条事件都被当成孤立告警。

建议状态机：

`new -> triaged -> investigating -> awaiting_context -> reinvestigating -> resolved -> archived`

每个案件至少记录：

- `case_id`
- `primary_event_id`
- `edge_ids`
- `status`
- `priority`
- `opened_at`
- `updated_at`
- `final_label`
- `final_confidence`
- `resolution_reason`

每个案件下还应维护：

- 关联事件列表
- 多轮补证记录
- central 推理时间线
- 下发动作记录

## Cross Edge Correlation

训练虽然暂缓，但跨 edge 关联要进入实施计划，而不是留到很后面再想。

central 至少要能回答：

- 当前主要威胁来自哪个 `edge`
- 哪些 `edge` 在同一时间窗出现同类行为
- 是否存在同一攻击源横跨多个 `edge`
- 某个目标资产是否正在被多点探测或分布式攻击

第一阶段不要求复杂图数据库，但需要有统一关联视图和可演进的数据模型。

## Dispatch And Control Loop

`central-agent` 需要具备基本调度能力，使系统成为真正的多 agent 协作，而非被动汇总。

建议支持的动作：

- `request_more_context`
- `request_correlated_flows`
- `increase_observation`
- `track_entity`
- `request_raw_window`

约束原则：

- central 只下发调查和观察动作，不直接改写 edge 主检测逻辑
- 所有动作必须具备 `case_id`、发起时间、超时时间和执行状态
- 动作执行结果必须回流案件时间线

## Correction Record Store

当前阶段不做训练，但必须先把纠错事实库落下来。

建议最小字段：

- `record_id`
- `case_id`
- `event_id`
- `edge_id`
- `flow_id`
- `edge_label`
- `edge_confidence`
- `central_label`
- `central_confidence`
- `correction_reason`
- `initial_evidence_summary`
- `retrieved_context_summary`
- `model_versions`
- `review_status`
- `created_at`

定位说明：

- 这张表当前是“纠错事实库”
- 未来可扩展为训练候选池
- 当前不自动进入训练流程

## Training Readiness Without Execution

虽然当前不执行训练，但现在就要预留以下能力：

- 模型版本字段统一写入事件、案件、纠错记录
- 纠错事实导出接口
- 样本审核状态字段
- 未来训练候选池与导出脚本的扩展点

明确约束：

- 本阶段不实现训练脚本
- 本阶段不实现自动样本清洗
- 本阶段不实现自动发布或灰度

## Implementation Phases

### Phase 1: Collaboration Foundation

- 升级 `edge -> central` 契约为 `event package`
- 建立 `case/event` 数据模型
- 建立 central 基础 `review loop`
- 建立 edge 最小补证接口
- 建立 `correction record store`

### Phase 2: Investigation Workflow

- 支持多轮补证
- 支持案件时间线和动作历史
- 支持 `awaiting_context` 等案件状态
- 支持 central 在案件内持续修正判断

### Phase 3: Global Correlation And Dispatch

- 建立跨 edge 关联视图
- 输出热点 edge、共同攻击源、扩散路径等全局结论
- 支持更多调度动作和调查策略

### Phase 4: Training Preparation

- 仅补齐训练预留接口、导出结构和审核状态
- 不执行训练流水线

## Risks And Mitigations

### Risk: Event Package 过重

缓解方式：

- 默认仅上传轻量摘要
- 重上下文一律走回拉
- 为可选字段和摘要数量设置上限

### Risk: Central Loop 演化为阻塞式串行处理

缓解方式：

- 案件状态机显式化
- 补证与分析分离
- 对未决案件允许异步恢复，不要求单次调用收敛

### Risk: Edge 被补证请求拖慢主链

缓解方式：

- 主检测链与补证链分离
- 分级缓存和 TTL
- 对原始窗口回拉做严格速率限制

### Risk: 纠错记录以后不可用于训练

缓解方式：

- 现在就把模型版本、证据摘要、补证摘要、审核状态写全
- 将纠错库按“事实层”设计，而不是只存一条最终文本说明

## Open Questions

以下问题不会阻塞当前设计成立，但在实现前需要进一步定量化：

- `event package` 各摘要字段的大小上限
- edge 侧缓存 TTL、容量和淘汰策略
- central 跨 edge 关联的第一版聚合窗口与优先级规则
- 控制台对案件时间线和调度动作的最小展示形态

## Decision Summary

本设计做出以下决策：

- 采用“分层证据协作”而不是“极简结果上报”
- `central-agent` 采用案件级持续 `agent loop`
- `edge-agent` 保持实时主链轻量化，但必须支持补证和调度
- 默认不上送原始证据，仅在受控回拉下获取小窗口原始数据
- 现在落地纠错事实库和训练预留字段，训练执行后续再接

一句话总结：

`edge-agent` 负责发现、压缩、保全和执行，`central-agent` 负责复核、追问、关联、调度和留档；系统从“结果上传”升级为“案件协作”，训练链路先预留、不执行。
