---
name: workspace-progress-runtime-design
description: 重设计工作台阶段链路与节点进度展示，并修复 deep_analysis 长耗时下的进度假死表达
type: project
status: active
updated_at: 2026-04-21
reason_active: 当前工作台进度区与旧版流程设计脱节，节点态表达不足，多 edge 展示语义不清；同时 deep_analysis 在长耗时样本下会出现前端进度长时间不动但后端仍在工作的假死观感
---

# Workspace Progress Runtime Design

## Goal

在不先扩展 `central-agent` 独立实时百分比协议的前提下，重做工作台的流程进度区，使其重新具备旧版那种“主流程清晰、阶段层级明确、进度可信”的体验，并将 `edge-agent` / `central-agent` 节点状态纳入同一套展示体系。

本轮设计同时覆盖一个直接影响该界面可信度的运行态问题：`deep_analysis` 长耗时期间，前端进度会长期停在固定百分比与固定计数，而后端实际仍在继续分类与轮询。界面必须正确表达这种状态，后端也必须补足持续进度心跳。

最终结果应满足以下目标：

- 工作台进度区在视觉结构上回归“流程优先”，而不是纯文本监控板
- 阶段卡、节点卡、摘要卡之间的信息层级清楚
- 单 edge 与多 edge 广播模式都有合理、不造假的进度表达
- `central-agent` 在没有真实百分比协议时仍有明确、可理解的状态表示
- `Tinba.pcap` 等慢样本下，不再出现“前端看起来卡死，但系统其实还在运行”的误导性体验

## Context

当前工作台主要由以下几块组成：

- [WorkspacePage.tsx](/root/anxun/console/frontend/src/pages/WorkspacePage.tsx)
- [ProgressBoard.tsx](/root/anxun/console/frontend/src/components/ProgressBoard.tsx)
- [StageDetailBoard.tsx](/root/anxun/console/frontend/src/components/StageDetailBoard.tsx)
- [ActiveTaskRail.tsx](/root/anxun/console/frontend/src/components/ActiveTaskRail.tsx)

存在的问题分成两类：

### 1. 展示结构问题

- 当前 `ProgressBoard` 基本只是若干段文本与百分比，视觉中心不明确
- 当前 `StageDetailBoard` 只是简单列表，无法形成旧版那种连续流程感
- `edge-agent` / `central-agent` 没有被当作一等运行节点来表达
- 多 edge 广播时，前端缺少节点层级的展示规则

### 2. 运行态可信度问题

在测试 `tinba.pcap` 时，工作台会停留在类似如下状态：

- 总体进度 `76%`
- `deep_analysis` 阶段进度 `45%`
- `124 / 270`
- `146 queued / 0 inflight / 124 completed`

但后端日志仍持续出现 API 请求。

调研结果表明，这不是“前端没轮询”的单一问题，而是当前 `deep_analysis` 的进度更新节奏存在缺口：

- `edge-agent` 在 `deep_analysis` 外层循环开始时回写一次 `overall_progress`、`stage_progress`、`stage_counters`、`last_progress_at`
- 随后进入逐个窗口的 `model_client.classify()` 调用期间，没有持续回写阶段内进度或心跳
- `console/backend` 只是透传最近一次快照，因此前端会长时间看到不变的百分比和计数

对应代码路径：

- [edge-agent/app/main.py](/root/anxun/edge-agent/app/main.py#L1083)
- [edge-agent/app/main.py](/root/anxun/edge-agent/app/main.py#L1098)
- [console/backend/app/main.py](/root/anxun/console/backend/app/main.py#L371)

## Problem Statement

本轮要解决的不是单纯“把 UI 做好看”，而是同时修复以下三个层面的错位：

1. 主流程展示不再像流程，而像调试输出
2. 节点进度缺少清晰模型，尤其是多 `edge-agent` 情况
3. 后端运行中但前端长时间不刷新的场景，会被用户误读成前端白屏、冻结或进度丢失

如果只做视觉换皮，不处理进度语义与心跳表达，界面仍然不可信。

## Non-Goals

- 不重做整个 console 信息架构
- 不在本轮为 `central-agent` 引入真实百分比协议
- 不在本轮重构广播任务为每个 edge 独立实时 snapshot API
- 不顺手重设计 archive / overview 页的整体结构
- 不引入新的消息总线或实时推送基础设施

## Design Principles

### 1. Workflow First

工作台应首先被读成一条正在推进的流程，而不是一组并列监控框。

### 2. Honest Progress

只展示系统真实知道的进度。不伪造多 edge 独立百分比，不把缺失心跳包装成“正常处理中”。

### 3. Node Awareness Without Noise

`edge-agent` 与 `central-agent` 必须成为一等节点，但节点信息不能抢走主流程的阅读中心。

### 4. Distinguish Slow From Stalled

长耗时和停滞必须是两种不同状态。用户需要知道系统是在慢，还是已经停止刷新。

### 5. Multi-Edge Must Degrade Gracefully

多 edge 模式下，如果后端没有逐节点 live progress，就要退化为聚合态加单节点实时态，而不是画出伪实时进度条。

## Scope

## In Scope

- 工作台阶段链路区的前端布局与组件重构
- 阶段卡、节点卡、任务摘要卡的字段设计
- 多 `edge-agent` 广播模式下的展示语义
- `deep_analysis` 长耗时期间的前端状态表达
- `edge-agent` 在 `deep_analysis` 中的持续 progress heartbeat 修正
- 与上述内容直接相关的前后端测试

## Out of Scope

- `central-agent` 实时百分比协议
- 每个广播 edge 的完整独立 snapshot 数据模型
- 归档页和系统总览页的大规模信息架构调整
- 非本问题直接相关的视觉重构

## Functional Requirements

### FR1. Summary Band

工作台顶部保留任务摘要带，展示：

- 任务状态
- 当前阶段
- 当前样本
- 总体进度

该区域是快速概览，不承担详细流程表达。

### FR2. Stage-Centric Workflow Cards

阶段链路区必须改为纵向流程卡片流，至少覆盖以下阶段：

1. `packet_intake`
2. `flow_sketch`
3. `svm_prefilter`
4. `windowed_reassembly`
5. `deep_analysis`
6. `archive_report`

每张卡片都要有明确的：

- 阶段标题
- 状态
- 阶段百分比
- 关键计数
- 阶段说明

### FR3. Node Lane

阶段链路区必须并置一个节点泳道区，包含：

- 单 edge 时的 `edge-agent` 卡
- 多 edge 时的 `edge cluster` 总卡与 edge 子卡
- `central-agent` 状态卡

### FR4. Single-Edge Truthful Progress

单 edge 模式下，`edge-agent` 卡展示真实 live progress：

- 当前阶段
- 百分比
- 最近心跳
- 队列摘要或阶段计数

### FR5. Multi-Edge Honest Degradation

多 edge 模式下：

- 显示一个 `edge cluster` 总卡
- 总卡展示目标 edge 数、运行中数、完成数、失败数
- 仅当前由 console 轮询并持有 live runtime 的 edge 子卡显示真实百分比
- 其他 edge 子卡只显示已知状态标签，不显示伪造百分比

### FR6. Central-Agent State Model

`central-agent` 卡本轮使用状态型表达，而非百分比型表达。至少支持：

- `等待接收`
- `归档中`
- `Case 生成`
- `复核中`
- `完成`
- `失败`

### FR7. Stage-Specific Counter Mapping

不同阶段卡必须显示对应类型的关键计数，而不是通用文本拼接：

- `packet_intake`: `packets_ingested / total_packets`
- `windowed_reassembly`: `queued / inflight / completed / total_windows`
- `deep_analysis`: `completed / total_windows` 为主，`queued / inflight` 为辅
- `archive_report`: `threats_generated / incidents_generated`

### FR8. Alive vs Stalled State

前端必须区分以下三类状态：

- 正常推进：百分比、计数或心跳持续变化
- 长耗时处理中：百分比短时不变，但心跳持续刷新
- 可疑停滞：心跳与进度超过阈值未刷新

### FR9. Deep Analysis Heartbeat

`edge-agent` 在 `deep_analysis` 阶段不能只在外层循环开始时更新快照。对于长时间分类批次，必须周期性刷新：

- `last_progress_at`
- 当前完成计数
- 当前队列计数
- 必要时的 message

### FR10. Recovery-Safe Rendering

刷新后恢复到进行中任务时，工作台必须：

- 恢复当前任务的阶段卡与节点卡
- 避免残留上一个任务的进度视图
- 当只有旧百分比但无新心跳时，显示“等待心跳恢复”而非继续冒充实时更新

## Technical Design

## Layout Model

工作台进度区改为三层：

### 1. Summary Band

保留现有四张摘要卡，但降低视觉重量，作为顶部概览。

### 2. Main Workflow Column

主列使用纵向阶段卡片流，当前阶段高亮。未开始阶段默认折叠为紧凑卡，当前阶段与已完成阶段可展示更多细节。

### 3. Node Lane Column

侧列展示运行节点：

- `edge-agent` 或 `edge cluster`
- `central-agent`

该列与主流程联动，但不取代主流程。

## Component Model

建议将现有 `ProgressBoard` 与 `StageDetailBoard` 的职责整合为新的流程组件，避免继续维持“一个文本板 + 一个列表板”的拆分。

建议的新组件边界：

- `WorkflowProgressPanel`
  - 负责总布局、摘要与主流程+节点泳道编排
- `StageProgressCard`
  - 负责单阶段视觉态与计数字段映射
- `NodeProgressLane`
  - 负责节点泳道与多 edge 聚合逻辑
- `NodeProgressCard`
  - 负责单节点卡展示

`ActiveTaskRail` 保留，但样式与交互需要与新流程区统一。

## Stage Card Content Model

每张阶段卡包含：

- 阶段序号
- 阶段名
- 当前状态：`done | active | queued | stalled | failed`
- 阶段百分比
- 主计数
- 辅助计数
- 结构化阶段说明
- 最近心跳或最近更新提示

后端 `message` 只作为补充文案来源，不直接原样堆到主视觉区。

## Node Progress Model

### Single Edge

单 edge 模式下，节点卡直接绑定当前 live task runtime：

- `edge-agent`
  - 当前阶段
  - 真实进度条
  - 最近心跳
  - 当前计数摘要

### Multi Edge

多 edge 模式下：

- `edge cluster` 总卡负责展示总体广播态
- 子 edge 卡逐个列出
- 只有当前 live edge 展示真实进度条
- 其他 edge 卡展示：
  - edge 标识
  - 已知状态
  - 是否已完成 / 失败 / 等待

如果未来后端提供逐 edge snapshot，可在不改主布局的前提下升级子卡显示能力。

### Central Agent

`central-agent` 状态来自结果归档和 case 复核相关元数据，不要求真实百分比。状态映射顺序如下：

1. 尚无归档事件：`等待接收`
2. 已产生归档上报动作：`归档中`
3. 已出现 case/correlation 相关结果：`Case 生成`
4. 触发 review 或 review 处理中：`复核中`
5. 归档或 review 完成：`完成`
6. 任一步骤返回 error：`失败`

## Progress Semantics

前端不再只根据百分比绘制状态，而是以“百分比 + 计数 + 最近心跳”的组合判断状态。

### Active

满足以下任一条件：

- 百分比变化
- 计数变化
- `last_progress_at` 在阈值内持续刷新

### Slow But Alive

百分比与计数暂时不变，但 `last_progress_at` 持续刷新。前端文案为“处理中，等待当前批次完成”。

### Stalled

当百分比、计数、心跳都超过阈值未变化时，前端进入 `stalled` 视觉态。该状态与 `failed` 分开，不使用同一错误表现。

## Deep Analysis Heartbeat Fix

当前 `deep_analysis` 的核心问题是：状态只在外层 while 循环开头更新，而单轮循环内可能同步完成多个长耗时 `classify()` 调用。

本轮修正要求：

- 每完成一个窗口分类后，立即更新一次任务快照
- 在单个窗口分类持续时间较长时，增加批次级心跳更新点
- `stage_counters` 至少持续反映：
  - `completed`
  - `queued`
  - `inflight`
  - `total_windows`
- `last_progress_at` 必须能证明任务仍在活跃推进

这样即使总百分比短时间不动，前端也能用心跳与计数判断“活着但慢”，而不是显示成静止假死。

## Error Handling

### Failed

- 阶段卡与节点卡进入失败态
- 优先显示失败节点与失败摘要
- 保留已完成阶段上下文

### Stalled

- 显示为停滞态，不等同失败
- 用户可看到最近心跳缺失和当前卡住的阶段

### Recovery

刷新恢复后：

- 若任务仍活跃，显示“已恢复到进行中的任务”
- 若只有旧快照无新心跳，显示“等待心跳恢复”
- 禁止继续显示上一个任务的残留阶段信息

## Testing Strategy

### Frontend

- 为新流程组件补充渲染测试：
  - 单 edge 活跃任务
  - 多 edge 广播任务
  - `central-agent` 各状态映射
  - `stalled` 与 `slow but alive` 区分
- 覆盖刷新恢复后的状态渲染

### Backend

- 为 `deep_analysis` progress heartbeat 增加测试：
  - 长耗时窗口期间 `last_progress_at` 持续更新
  - `completed / queued / inflight` 在推进时变化
- 验证 `console/backend` 能透传新的 heartbeat 节奏

### Manual Verification

至少使用以下样本验证：

- `tinba.pcap`
- 单 edge demo 样本
- 多 edge 广播 demo 样本

验收重点：

- 工作台不再出现纯文本堆叠式进度区
- 多 edge 节点表达清楚且不伪造进度
- `deep_analysis` 长耗时期间前端不会无解释地长期冻结在同一进度

## Risks

- 若本轮只做前端而不修正 `deep_analysis` heartbeat，UI 仍会被真实后端缺口拖垮
- 若在多 edge 模式下错误绘制所有 edge 的独立百分比，会制造新的“看起来很细，但其实不真实”的问题
- 若继续沿用当前 `ProgressBoard` / `StageDetailBoard` 的职责分裂，后续维护成本仍高

## Open Decisions Resolved

本轮已确认以下设计决策：

- 采用接近方案 `B` 的“双层流程 + 节点泳道”方向
- 多 edge 采用“聚合总卡 + 当前 live edge 真实进度 + 其他 edge 状态标签”的降级策略
- `central-agent` 本轮使用状态节点，不要求真实百分比
- `deep_analysis` 假死问题纳入同一轮范围，不拆到后续再处理
