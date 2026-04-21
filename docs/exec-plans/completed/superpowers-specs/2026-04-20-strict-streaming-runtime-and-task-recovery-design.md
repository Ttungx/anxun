---
name: strict-streaming-runtime-and-task-recovery-design
description: 以严格流式语义重构 edge-agent 执行模型，并围绕真实运行时快照重建 console 前端任务恢复与进度展示
type: project
status: active
updated_at: 2026-04-20
reason_active: 当前实现虽然补入了六阶段名称、窗口模块和进度字段，但 edge-agent 仍以整包解析后的批处理为主，前端也缺少刷新恢复与可信进度表达，尚未严格落实 docs/superpowers 的流式窗口化设计
---

# Strict Streaming Runtime And Task Recovery Design

## Goal

在不引入外部消息队列、不重做 central-agent 核心协议的前提下，把当前系统从“批处理主导 + UI 层伪装流式”改成“严格流式语义驱动 + 前端基于运行时快照恢复与展示”的模型，达成以下目标：

- `edge-agent` 在开发态也以逐包或小批回放方式推进，而不是先完整解析 `pcap` 再统一下游处理
- `console/frontend` 刷新或重进后，能够自动恢复最近一个未完成任务，并允许在多个进行中任务之间切换接管
- 工作台与总览页基于同一份任务运行时快照展示真实总体进度、阶段进度、阶段计数和流式健康度
- 未知阶段值、缺失字段、短时同步失败不再引发白屏或“看起来停住了”的假象
- 系统真正落实 `docs/superpowers` 中定义的 `packet_intake -> flow_sketch -> svm_prefilter -> windowed_reassembly -> deep_analysis -> archive_report` 语义

## Context

本轮用户复测暴露出两类问题：

1. 前端稳定性与恢复语义不足：
   - 检测过程中偶发白屏
   - 刷新重进后，当前任务进度不再更新
   - 工作台与总览中的进度条和流程模块表达弱，无法支撑真实运维判断

2. 底层执行语义仍不够严格：
   - 当前 `edge-agent` 虽然引入了六阶段命名、窗口重组和深度分析调度模块，但主流程仍先 `process_pcap()` 产出完整 `flows`
   - 之后再统一执行 `svm_prefilter -> windowed_reassembly -> deep_analysis`
   - 这本质上仍是“批处理主导 + 下游窗口化”，而不是设计文档要求的“仿真态也遵循真实流式处理语义”

因此，前端问题与后端问题不能分离看待：如果执行语义不真实，进度与流程模块无论怎么美化都不可信；如果前端不具备恢复和快照消费能力，后端再真实也会在刷新后丢失可见性。

## Problem Statement

当前系统的主要缺陷不是单个组件 bug，而是缺少统一的运行时模型：

- `edge-agent` 缺少真正的流式回放驱动器
- 任务真实执行状态没有被收敛为可恢复、可订阅的 `runtime snapshot`
- `console/frontend` 只依赖 React 内存态，没有任务恢复指针和进行中任务列表
- 工作台与总览页没有围绕“真实执行状态”做信息分层，而是把阶段、说明、进度条混合展示

本轮设计需要同时解决以下问题：

- 如何让开发态严格遵守流式回放与窗口封装语义
- 如何把底层执行状态组织为前后端共享的运行时快照
- 如何让前端在刷新、重进、多任务共存时仍能稳定恢复和追踪任务
- 如何把真实运行态转成更清晰的流程模块与进度表达

## Design Principles

### 1. Runtime Truth Over UI Approximation

前端不能再推导或猜测任务状态，必须消费后端运行时快照。

### 2. Streaming Replay Drives Everything

严格流式语义的主语是“回放游标推进”，不是“全量 flow 列表处理完成后再分阶段展示”。

### 3. Recovery Is A First-Class Capability

任务恢复不是补充功能，而是任务跟踪模型的基础能力。刷新后还能接上，才配称为任务工作台。

### 4. One Snapshot, Multiple Views

工作台与总览页可以有不同视角，但必须基于同一份运行时快照，不能出现两套语义。

### 5. Safe Degradation Beats White Screen

未知阶段、字段缺失、短时轮询失败都必须降级展示，不能导致白屏或错误终态。

## Scope

### In Scope

- `edge-agent` 严格流式回放执行模型
- `edge-agent` 运行时快照与进行中任务摘要模型
- `console/backend` 透传恢复所需任务摘要与运行时状态
- `console/frontend` 的任务恢复机制、轮询恢复、工作台重构、总览最近活跃任务重构
- 与上述改动直接相关的测试、文档与回归用例

### Out of Scope

- central-agent 核心数据模型重构
- 引入 Kafka / Redis Stream / RabbitMQ 等外部基础设施
- 多 edge 广播协议大改
- 完整历史任务归档中心化查询系统

## Functional Requirements

### FR1. Strict Streaming Replay In Development

开发态处理 `pcap` 时，`edge-agent` 必须按逐包或小批 packet 回放推进，不得先完整解析为所有 flow 再开始下游阶段。

### FR2. Runtime Snapshot As Source Of Truth

后端必须为每个进行中任务维护统一的 `TaskRuntimeSnapshot`，并通过 API 对外暴露。

### FR3. Auto-Recovery On Refresh

前端刷新或重新进入后，必须默认恢复最近一个未完成任务，并自动重启轮询。

### FR4. Multi-Task Takeover

如果同时存在多个未完成任务，前端必须提供“进行中任务列表”，允许用户切换接管。

### FR5. Real Overall And Stage Progress

前端必须同时展示：

- `overall_progress`
- `stage_progress`
- `stage_counters`
- `last_progress_at`
- `stalled_reason` 或等价提示

### FR6. Workspace Information Hierarchy

工作台必须拆分为：

- 恢复与接管层
- 主进度板
- 阶段详情板

### FR7. Overview Operational View

总览页必须提供最近活跃任务视图，并展示：

- 当前阶段
- 总体进度
- 当前阶段进度
- 流式健康指标

### FR8. No White Screen On Unknown Status

前端遇到未知阶段值、缺失字段、同步失败时，只能进入降级态，不得白屏。

## Technical Design

## Part 1: Strict Streaming Runtime

### Current Gap

当前 `edge-agent/app/main.py` 的主流程是：

1. `process_pcap()` 解析出完整 `flows`
2. 遍历 `flows` 做 `svm_prefilter`
3. 命中后组装窗口
4. 再送入 `deep_analysis`

这仍然是“批处理优先”的模型。

### Target Runtime Model

新的执行模型拆分为 4 个运行时单元：

#### 1. `StreamingReplayDriver`

职责：

- 逐包或小批 packet 回放 `pcap`
- 维护任务回放游标
- 将 packet 推入 `FlowSketchStore`
- 定期生成阶段快照

关键输出：

- `packets_ingested`
- `replay_cursor`
- `overall_progress` 基线

#### 2. `FlowSketchStore`

职责：

- 为每条流维护轻量草图
- 记录 `first_seen_at / last_seen_at / packet_count / byte_count / last_packet_flags`
- 满足评估条件时触发 `svm_prefilter`

约束：

- 只保留粗筛必需统计
- 不承担深度语义上下文存储

#### 3. `WindowAssemblyRuntime`

职责：

- 对命中可疑的流创建唯一活跃窗口
- 接收后续 packet 并更新窗口
- 满足 `packet_limit / time_limit / idle_timeout / FIN/RST` 时封窗
- 封窗后立即投递到分析队列

关键约束：

- 同一条流同一时刻只能有一个活跃窗口
- 窗口封闭后才能开启下一个

#### 4. `DeepAnalysisRuntime`

职责：

- 管理窗口队列
- 控制并发上限
- 合并邻近窗口
- 处理低置信命中 promotion
- 更新 `queued / inflight / completed`

### Runtime Progress Semantics

阶段进度不再靠静态映射，而由运行时计数器直接驱动：

- `packet_intake`: 基于回放游标推进
- `flow_sketch`: 基于已建立草图数 / 当前活跃草图数推进
- `svm_prefilter`: 基于已评估草图数推进
- `windowed_reassembly`: 基于已封窗数 / 活跃窗口数推进
- `deep_analysis`: 基于 `completed / total_windows` 与队列健康度推进
- `archive_report`: 基于结果汇总与上报完成度推进

## Part 2: Task Runtime Snapshot

### Snapshot Model

定义统一运行时快照 `TaskRuntimeSnapshot`，至少包含：

- `task_id`
- `status`
- `stage`
- `overall_progress`
- `stage_progress`
- `stage_counters`
- `last_progress_at`
- `updated_at`
- `stalled_reason`
- `recoverable`
- `replay_cursor`
- `active_window_count`
- `queue_depth`
- `recent_stage_events`

### Active Task Summary

为前端恢复和列表展示新增轻量摘要 `ActiveTaskSummary`：

- `task_id`
- `status`
- `stage`
- `overall_progress`
- `last_progress_at`
- `updated_at`
- `filename`
- `recoverable`

### Backend API Contract

保留：

- `GET /api/status/{task_id}` 用于单任务快照轮询

新增：

- `GET /api/tasks/active`

用途：

- 刷新恢复最近任务
- 工作台进行中任务列表
- 总览最近活跃任务卡

## Part 3: Frontend Recovery Model

### Session Pointer

前端引入本地持久化的 `task session pointer`，保存：

- `task_id`
- `selected_at`
- `last_seen_status`
- `is_user_pinned`

### Recovery Rules

- 刷新后默认恢复最近一个未完成任务
- 若存在多个未完成任务：
  - 默认恢复最近一个
  - 同时展示进行中任务列表
  - 用户可切换接管
- 若用户 pin 某个任务，下次优先恢复该任务
- 已完成或失败任务可展示最后快照，但不继续轮询

### Polling Rules

- 仅对当前接管任务保持轮询
- 切换任务时先取消旧轮询
- 页面恢复时先拉取一次快照，再决定是否继续轮询
- 连续失败时进入 `syncing / reconnecting` 降级态
- 仅当后端显式返回 `failed` 时，前端才进入失败态

## Part 4: Workspace Redesign

### Layer 1. Recovery And Takeover Rail

职责：

- 展示最近进行中的任务
- 明确当前接管任务
- 提供“自动恢复中”与“手动切换”入口

### Layer 2. Primary Progress Board

职责：

- 突出总体进度
- 单独突出当前阶段进度
- 展示当前阶段关键计数器
- 显示 `last_progress_at`、`stalled_reason`、同步状态

示例指标：

- `120 / 950 flows prefitered`
- `29 queued / 2 inflight / 21 completed`

### Layer 3. Stage Detail Board

六个阶段以真正的状态模块呈现，每个模块显示：

- 阶段名
- 状态：`done | active | queued | stalled | failed`
- 关键计数
- 当前阶段展开细节

## Part 5: Overview Redesign

### Recent Active Task Card

展示最近活跃任务的核心状态：

- 当前阶段
- 总体进度
- 当前阶段进度
- 当前队列健康度

### Stateful Workflow Chain

流程链路由装饰型改为状态型：

- 每阶段有明确状态颜色与标记
- 能看出卡在哪一段，而不只是看到一个标签

### Stream Health Band

总览新增高信号运行指标：

- `packets ingested`
- `windows queued`
- `windows inflight`
- `deep analysis throughput`

## Error Handling

### Unknown Stage Values

前端必须提供 `unknown / syncing` 降级态，不得因未识别阶段值崩溃。

### Missing Snapshot Fields

缺失字段时必须显示占位值，不得直接访问导致白屏。

### Short Sync Failures

轮询或恢复失败时先进入重连态，而不是立刻失败。

### Runtime Stalls

`stalled` 必须基于“线程仍存活但长时间无推进”语义，而不是基于前端超时猜测。

## Testing Strategy

### Edge-Agent

- 回放驱动单测
- 流草图状态推进单测
- 窗口封闭规则单测
- 深度分析队列与并发单测
- `TaskRuntimeSnapshot` 合约测试

### Console Backend

- `GET /api/tasks/active` 合约测试
- 软超时 / stalled 语义测试
- 任务恢复摘要透传测试

### Frontend

- 刷新后自动恢复最近任务测试
- 多个进行中任务切换接管测试
- 未知阶段值降级测试
- `syncing / reconnecting` 降级测试
- 工作台主进度板与阶段详情板渲染测试
- 总览最近活跃任务与流程链路测试

## Risks

### 1. Runtime Refactor Scope Expansion

若直接在现有大函数上继续堆逻辑，复杂度会失控。必须拆成运行时单元。

### 2. Snapshot Drift

若工作台与总览消费不同数据来源，会再次出现语义漂移。必须统一快照来源。

### 3. Recovery Ambiguity

若不明确“最近任务”和“pin 任务”的优先级，恢复行为会令用户困惑。

### 4. False Streaming

如果仍保留“先全量解析 flows，再统一下游处理”的主流程，就不应宣称严格流式已经完成。

## Implementation Direction

建议将实现拆成两个紧耦合子项目并串行落地：

1. `Strict Streaming Runtime`
   - 重构 `edge-agent` 执行语义
   - 引入运行时快照与 active task summary

2. `Task Recovery And Progress UX`
   - 实现前端恢复机制
   - 重构工作台与总览的进度与流程模块
   - 做白屏防护和降级态

这两部分应共享同一份任务运行时快照契约，避免再出现“后端已经进入新模型、前端仍按旧模型讲故事”的问题。
