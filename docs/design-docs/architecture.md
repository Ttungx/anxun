---
name: architecture
description: console + edge-agent + central-agent 协同架构与端云契约边界
type: project
---

# Console + Edge-Agent + Central-Agent 架构规范

## 1. 逻辑拓扑

```text
console (统一控制台)
  ├─► edge-agent (边缘执行型 agent)
  │     ├─► svm-filter-service
  │     └─► central-edge-model-service
  └─► central-agent (中心编排型 agent)

edge-agent ──► central-agent
  默认传输 event package + retrieval handle
  禁止默认传输原始 pcap/payload/完整十六进制包

central-agent ──► edge-agent
  按案件按需回拉 context
  下发 investigation / observation actions
```

## 2. 三层平面

- `console`：控制平面（管理员入口、统一操作与查看）
- `edge-agent`：边缘执行平面（本地检测闭环、证据缓存、取证执行）
- `central-agent`：中心认知平面（案件编排、复核纠错、跨 edge 关联）

## 3. 服务职责边界

### 3.1 console（统一控制台）

Owned:

- 统一管理员入口
- 浏览多个 `edge_id` 的状态、报告、案件、纠错记录
- 触发单 Edge 分析、案件复核和全网综合研判
- 展示 scenario manifest 库并生成 scenario dry-run 编排结果

Not owned:

- 流量检测流程实现
- 边缘特征/分类推理实现
- 中心推理模型内部实现
- scenario dry-run 不执行真实 pcap 检测，不下发 edge 动作，不调用 central-agent 推理

### 3.2 edge-agent（边缘检测智能体）

Owned:

- 本地 pcap 处理、五元组重组、双重截断
- 调用 `svm-filter-service` 与共享 `central-edge-model-service`
- 执行 `sense -> assess -> cache -> act` loop
- 生成 `event package`
- 保留短期 evidence cache 与 retrieval handle
- 执行 central 下发的 `increase_observation` / `track_entity` 等动作

Not owned:

- 跨 Edge 综合研判
- 中心案件编排
- 管理员全局视图

### 3.2 central-edge-model-service（共享 edge 分类模型服务）

Owned:

- 托管共享 edge 分类基础模型
- 暴露 OpenAI-compatible `/v1/chat/completions`
- 为 future adapter 接入预留配置位

Not owned:

- 边缘 prompt 生成
- JSON 分类契约解析
- `central-agent` 的外部 API 路径

### 3.3 central-agent（中心智能体）

Owned:

- 接收 `event package` 并建立案件
- `central-agent` review runtime may be implemented by `legacy` imperative logic or a LangGraph workflow.
- This runtime choice is internal to central cognition plane and does not alter the edge/cloud contract.
- 执行 `ingest -> triage -> investigation -> resolution` loop
- 复核 edge 标签、补充置信度、写入 correction record
- 做跨 edge 关联与案件时间线维护
- 向 edge 发起 context retrieval 和 investigation actions

Not owned:

- 重新执行边缘检测主链
- 接收默认原始 pcap/payload
- console 展示层

## 4. 双层 Agent Loop

### 4.1 edge-agent loop

- `sense`
  - 接收和重组流量，保持现有五阶段检测主链
- `assess`
  - 输出第一版标签、分数和 evidence 摘要
- `cache`
  - 写入 `(event_id, evidence_id)` 级别的短期证据缓存
- `act`
  - 响应 central 的取证和观察动作，不阻塞主检测链

### 4.2 central-agent loop

- `ingest`
  - 接收 `event package`、去重、挂入案件
- `triage`
  - 当前 review loop 决定 `confirm / correct / request_more_context`
- `investigation`
  - 调 edge retrieval、查历史案件、构建 correlation summary
  - 当案件需要补证或后续观察时，下发 `increase_observation` / `track_entity`
- `resolution`
  - 产出最终标签、置信度、理由、影响范围，并写入 correction record

#### 跨 Edge 关联信号

`central-agent` 的 `correlation_summary` 必须说明信号来源、涉及的 `edge_id`、对应 `event_id` 和时间窗：

- `cross_edge_signals`：跨 Edge 共享的 identity 和 IOC 信号列表
- `cross_edge_signal_count`：跨 Edge 信号数量
- `time_window`：案件首末事件时间窗

`case_reviewed` payload 必须保留 `review_scope`、`signal_count` 与 `top_signals`，方便 `console` 直接展示跨 Edge 依据：

- `review_scope`：`cross_edge` 或 `single_edge`
- `correlated_edge_ids`：涉及的 Edge ID 列表
- `signal_count`：跨 Edge 信号总数
- `top_signals`：前 3 个最重要信号的摘要

这些关联信号只能来自已允许上云的结构化字段（如 `event.identity.host_id`、`event.lightweight_evidence.iocs`），不能通过默认原始 `payload` 或 `pcap` 推导。

## 5. 通信 Allowlist / Denylist

### 5.1 Allowlist

| 调用链 | 状态 | 说明 |
|------|------|------|
| `console -> edge-agent` | ✅ | 检测任务提交、状态查询、结果查看 |
| `edge-agent -> svm-filter-service` | ✅ | 边缘侧初筛 |
| `edge-agent -> central-edge-model-service` | ✅ | 共享 edge 分类 |
| `edge-agent -> central-agent` | ✅ | 上报 `event package` |
| `central-agent -> edge-agent` | ✅ | context retrieval / action dispatch |
| `console -> central-agent` | ✅ | Edge/Case/Correction 查询、案件复核、分析触发 |
| `console -> scenario manifests` | ✅ | 本地 manifest 读取与 dry-run 展示，不触发真实检测 |

### 5.2 Denylist

| 调用链/数据 | 状态 | 原因 |
|------|------|------|
| `console -> svm-filter-service` | ❌ | 绕过边缘治理边界 |
| `console -> central-edge-model-service` | ❌ | 绕过边缘治理边界 |
| `central-agent <- raw pcap/payload` | ❌ | 隐私与带宽红线 |
| `central-agent` 自动触发全网分析 | ❌ | 当前阶段仍要求手动触发 |
| `central-agent` 直接接管 edge 主检测链 | ❌ | 保持边缘实时性与隔离性 |
| `scenario dry-run -> edge-agent/central-agent` | ❌ | P4 仅做编排预演，不执行真实流量或推理链路 |

## 6. 端云契约边界

### 6.1 Event Package（当前协作主契约）

当前 `edge-agent -> central-agent` 的主契约为 `EventPackageIn`，顶层结构为：

- `edge_id`
- `event_id`
- `flow_id`
- `session_id`
- `source`
- `reported_at`
- `event`

其中 `event` 真实字段包括：

- `identity`
- `flow_summary`
- `edge_assessment`
- `lightweight_evidence`
- `local_context`
- `retrieval_handle`

### 6.2 Report Archive（保留能力）

`EdgeReportIn` 仍作为 central 侧历史报告归档与旧视图兼容契约存在，用于：

- Edge 报告归档
- console 历史报告展示
- 旧的单 Edge / network analysis 入口

### 6.3 Retrieval Handle

`retrieval_handle` 至少包含：

- `evidence_id`
- `cache_ttl_seconds`
- `available_levels`
- `max_raw_window_seconds`
- `supports_correlated_flows`
- `supports_followup_tracking`

central 通过它按需回拉：

- `summary_plus`
- `evidence_plus`
- `correlated_flows`
- `raw_window`

## 7. 上云白名单 / 黑名单

### 7.1 白名单

- 五元组
- 流元信息（包数、字节数、时间窗）
- edge 标签、LLM 标签、置信度、规则/特征摘要
- 压缩后 token、异常字段、少量脱敏片段
- retrieval handle、缓存 TTL、可回拉级别
- correction record 中的事实字段

### 7.2 黑名单

- 原始 pcap 二进制
- 原始 payload
- 完整十六进制包内容
- `flow_text`
- 边缘 prompt 或模型全文输出
- 本地路径、内部 URL、环境变量、异常栈
- 过程态字段：`progress`、`stage`、`message`

## 8. 案件与状态边界

### 8.1 edge-agent task state

`pending | flow_reconstruction | svm_filtering | llm_inference | completed | failed`

### 8.2 central-agent case state

当前已落地：

- `new`
- `resolved`

当前通过 `case_timeline` 补充案件推进语义，例如：

- `event_ingested`
- `context_requested`
- `edge_action_dispatched`
- `case_reviewed`

规则：

- 边缘检测态与中心案件态必须解耦
- 单 Edge 报告视图与案件复核视图必须解耦
- `console` 只展示状态，不创造独立业务状态

### 8.3 scenario dry-run state

P4 scenario dry-run 是 console backend 的进程内演示状态，用于把 `console/backend/app/scenarios/manifests/*.skeleton.json` 转换为可展示的编排计划：

- run status：`completed_dry_run` 或 `failed`
- step status：`completed_dry_run` 或 `skipped_no_pcap`
- expectation status：`dry_run_ready` 或 `not_applicable`

该状态不进入 central-agent 案件库，不修改 edge-agent task state，不代表真实检测已执行。

## 9. 失败隔离策略

- 某个 `edge-agent` 任务失败，只影响该边缘任务，任务状态标记为 `failed` 并保留明确错误信息
- `edge-agent` 不可达时，console 不再生成 mock result，必须返回明确失败状态
- `edge-agent -> central-agent` 上报失败，不得阻断边缘闭环完成
- `central-agent -> edge-agent` 回拉失败，只影响当前案件调查，不影响 edge 主链
- `central-agent` 单案件复核失败，不得破坏已归档报告
- `central-agent` 全网分析失败，不得影响单 Edge 查询与案件查看

## 10. 当前阶段守则

- `console` 是唯一统一控制台
- 每个 Edge 可独立完成检测、查看和上报
- `central-agent` 负责案件编排、纠错和关联，而非重新检测
- 全网综合研判仍只允许管理员手动触发
- 严禁默认原始 pcap/payload 上云
- 训练执行当前仍 deferred，但 correction record 和导出准备已进入架构事实
