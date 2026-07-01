---
name: architecture
description: console + edge-agent + central-agent 架构、核心信仰、端云契约与流量分词规范
type: project
---

# 架构规范

## 1. 逻辑拓扑

```text
console (统一控制台)
  ├─► edge-agent (边缘执行型 agent)
  │     ├─► svm-filter-service
  │     └─► central-edge-model-service
  └─► central-agent (中心编排型 agent)

edge-agent ──► central-agent   (event package + retrieval handle，禁止原始 pcap/payload)
central-agent ──► edge-agent   (按需回拉 context，下发 investigation / observation actions)
```

## 2. 三层平面

| 平面 | 服务 | 职责 |
|------|------|------|
| 控制平面 | `console` | 管理员入口、统一操作与查看 |
| 边缘执行平面 | `edge-agent` | 本地检测闭环、证据缓存、取证执行 |
| 中心认知平面 | `central-agent` | 案件编排、复核纠错、跨 edge 关联 |

## 3. 核心信仰与红线

1. `console` 是唯一统一控制台，不允许旁路调用 `svm-filter-service` / `central-edge-model-service`。
2. `edge-agent` 必须可独立完成边缘检测闭环。
3. `central-agent` 消费结构化情报、编排案件复核，不重跑边缘检测。
4. 全网综合研判由 `central-agent` 后台自动攒批触发，可通过环境变量关闭降级；管理员仍可手动复核单案。
5. 端云链路永远优先带宽与隐私安全——**禁止原始 pcap/payload/完整十六进制包上云**。

**技术栈红线**：禁止 torch/tensorflow/transformers 进 `edge-agent`；禁止 pandas 进运行时；`central-agent` 不本地常驻巨型模型（仅外部 LLM API）。

## 4. 双层 Agent Loop

### edge-agent: `sense → assess → cache → act`

- **sense**：接收和重组流量，五阶段检测主链（流重组 → 双重截断 → SVM 初筛 → 跨模态分词 → LLM 推理）
- **assess**：输出标签、分数和 evidence 摘要
- **cache**：写入 `(event_id, evidence_id)` 级别的短期证据缓存
- **act**：响应 central 的取证和观察动作，不阻塞主检测链

### central-agent: `ingest → investigate → adjudicate → resolve`

central-agent 由 `CentralAgentRunner`（agent loop）驱动：LLM 经原生 function calling 编排只读取证工具与（仅 adjudicate）写入工具，按 intent 划分工具白名单与循环上限。三个 intent 对应 central 在检测链路中的角色：

- **ingest**：接收 event package、去重、挂入案件（建案即写 `event_ingested` timeline）
- **investigate**（`/network/analyze`、`/edges/{id}/analyze`，只读工具）：跨 edge / 跨时间关联推理——`get_correlation`、`search_threat_history`、`get_edge_posture`、受 `context_budget` 约束的 `fetch_edge_context`
- **adjudicate**（`/cases/{id}/review`，全部工具含写入）：对 edge 结论做 `confirm / correct / request_more_context`，可 `resolve_case`、`record_correction`、`dispatch_edge_action`
- **advise**（`/chat`，只读工具）：管理员态势顾问，基于当前态势回答自由提问
- **resolve**：产出最终标签、置信度、理由，写入 correction record；每次 tool call 写 `tool_executed` timeline（可审计、可回放）

> 当前状态：`/review` 已迁移到 Runner 的 adjudicate intent；Branch A 低信号场景仍保留确定性 request_more_context 快路径。
> `central-agent` 另含两条后台自动链路：
> - **攒批研判**：周期扫描 `status='new'` 案件，按 case 锁 + 并发上限做轻量第二意见。
> - **跨 edge 关联**：事件上云后按 `flow_summary.dst_ip` 归并命中同一境外 IP 的跨 edge 事件。

机制约束：`max_iter`（默认 8）兜底防 LLM 死循环；`context_budget`（默认 3）限制端云回拉次数；工具参数双重校验（Pydantic + edge_client SSRF/正则）；LLM 只在确定性情报解读（`get_flow_intel` 的特征阈值规则）之上推理，不接触原始 pcap/payload。

## 5. 通信 Allowlist / Denylist

| 调用链 | 状态 |
|------|------|
| `console → edge-agent` | ✅ 检测任务、状态查询、结果查看 |
| `edge-agent → svm-filter-service` | ✅ 边缘侧初筛 |
| `edge-agent → central-edge-model-service` | ✅ 共享 edge 分类 |
| `edge-agent → central-agent` | ✅ 上报 event package |
| `central-agent → edge-agent` | ✅ context retrieval / action dispatch |
| `console → central-agent` | ✅ 查询、复核、分析、chat |
| `console → svm/model-service` | ❌ 绕过边缘治理边界 |
| `central-agent ← raw pcap/payload` | ❌ 隐私与带宽红线 |
| `central-agent` 后台攒批研判 / 跨 edge 关联 | ✅ 自动触发（可配置关闭） |

## 6. 端云契约：Event Package

`edge-agent → central-agent` 的主契约为 `EventPackageIn`，包含 `edge_id`、`event_id`、`flow_id`、`source`、`reported_at`、`event`。

`event` 内部字段：`identity`、`flow_summary`、`edge_assessment`、`lightweight_evidence`、`local_context`、`retrieval_handle`。

**上云白名单**：五元组、流元信息、edge 标签/置信度、压缩 token、retrieval handle、correction record 事实字段。

**上云黑名单**：原始 pcap/payload、完整十六进制包、`flow_text`、边缘 prompt/模型全文输出、本地路径/URL/环境变量/异常栈。

## 7. 流量分词与双重截断

| 约束 | 阈值 |
|------|------|
| 时间窗口 | ≤ 60 秒 |
| 包数量 | ≤ 前 10 个包 |
| Token 长度 | ≤ 690 |

32 维特征向量定义见 `services/svm-filter-service/feature_extractor.py`（统一真源），涵盖基础统计(0-7)、协议类型(8-11)、TCP 行为(12-19)、时间(20-23)、端口(24-27)、地址(28-31)。

## 8. 服务状态

### edge-agent task state

`pending | flow_reconstruction | svm_filtering | llm_inference | completed | failed`

### central-agent case state

`new | resolved | merged`，通过 `case_timeline` 补充 `event_ingested`、`context_requested`、`edge_action_dispatched`、`case_reviewed`、`tool_executed`（agent loop 工具调用审计）语义。

### 10.1 central-agent 环境变量

| 环境变量 | 默认 | 说明 |
|----------|------|------|
| `CENTRAL_AGENT_BATCH_ADJUDICATOR_ENABLED` | `true` | 攒批自动研判开关 |
| `CENTRAL_AGENT_BATCH_ADJUDICATOR_INTERVAL` | `30` | 研判扫描周期（秒） |
| `CENTRAL_AGENT_BATCH_ADJUDICATOR_CONCURRENCY` | `3` | 最大并发研判数 |
| `CENTRAL_AGENT_CROSS_EDGE_CORRELATION_ENABLED` | `true` | 跨 edge 关联开关 |
| `CENTRAL_AGENT_CROSS_EDGE_CORRELATION_HOURS` | `24` | 跨 edge 回看窗口（小时） |

## 9. 失败隔离

- 单个 edge 任务失败只影响该边缘任务。
- edge-agent 不可达时 console 返回明确失败状态，不生成 mock。
- edge → central 上报失败不阻断边缘闭环。
- central → edge 回拉失败只影响当前案件。
- central 单案件复核失败不破坏已归档报告。

## 10. 工程指标红线

| 指标 | 目标 | 红线 |
|------|------|------|
| SVM 推理延迟 | < 1ms | > 10ms 告警 |
| LLM 推理延迟 | < 100ms | > 500ms 告警 |
| 端到端检测延迟 | < 5s | > 30s 超时 |
| 带宽压降率 | > 70% | < 50% 不达标 |
| SVM 异常召回率 | > 85% | < 70% 不达标 |
