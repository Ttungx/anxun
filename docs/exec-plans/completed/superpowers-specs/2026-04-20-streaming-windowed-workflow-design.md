---
name: streaming-windowed-workflow-design
description: 将当前离线批处理检测链路改为仿真态流式处理，修复 Tinba 假失败、假进度和粗筛后无窗口重组的问题
type: project
status: active
updated_at: 2026-04-20
reason_active: 当前 Tinba.pcap 在开发环境下会被 console 先判失败，但 edge-agent 与模型服务仍继续执行，且阶段进度是固定映射值，不反映真实处理状态；同时现有工作流未在粗筛后按窗口重组，导致慢样本几乎全量落入深度分析
---

# Streaming Windowed Workflow Design

## Goal

在不引入外部消息队列、不过度改动 central-agent 核心协议的前提下，将当前 `console -> edge-agent -> central-agent` 的离线批处理检测链路改为“仿真态也遵循真实流式处理语义”的窗口化工作流，使系统满足以下目标：

- `Tinba.pcap` 等慢样本不再出现“前端已失败，但后端仍继续运行”的状态错位
- 前端阶段链路展示真实阶段和真实进度，而不是硬编码常量
- `SVM` 粗筛之后，命中的流量不再直接以整条截断流送入下游，而是按混合窗口重组为分析单元
- 深度分析具备背压、并发上限和慢任务可见性，不再把大样本一次性冲进模型服务
- 仿真态的处理语义与真实流式链路一致，便于后续迁移到真实在线环境

本轮目标是工作流真实性、状态可信度和可扩展性修复，不是训练新模型，也不是引入全新的基础设施。

## Context

当前用户在开发环境中测试 `data/test_traffic/demo_show/Tinba.pcap` 时，出现了三类结构性问题：

1. `console` 先将任务判为失败，但 `edge-agent` 与 `central-edge-model-service` 日志显示后续处理仍在继续
2. 前端阶段链路只展示粗粒度的 `flow_reconstruction / svm_filtering / llm_inference`，并将阶段映射成固定百分比，不能反映真实阶段内推进
3. `Tinba.pcap` 在当前实现下被切成大量碎流，`SVM` 仅过滤掉极少数流量，导致几乎全量进入深度分析，处理时长失控

本次调研得到的关键事实如下：

- `console/backend` 的 `_process_single_edge_detection()` 会轮询 `edge-agent` 状态；到达轮询上限后，直接将 console 侧任务标记为 `failed`
- `edge-agent` 在该时刻并未失败，而是仍处于 `llm_inference` 阶段，因此出现“控制面先失败、执行面继续运行”的错位
- 当前前端显示的阶段进度不是来自 `edge-agent` 的真实阶段内进度，而是 `console/backend` 的固定阶段映射
- `Tinba.pcap` 被解析为 `8505` 条流，`SVM filtering complete: 2 normal, 8503 anomaly`，导致后续深度分析队列几乎失控

这些问题说明，当前系统虽然名义上分成多个阶段，但本质上仍是“整份 pcap 离线批处理”，没有真正以流式窗口为单位控制下游负载。

## Problem Statement

当前系统的问题不是单个超时配置错误，而是工作流单位定义错误：

1. `SVM` 的输入单位和下游分析单位没有分层
2. 粗筛后的可疑流量没有按窗口重组，直接以截断流对象继续下发
3. `console` 把自己的轮询预算当成任务真实生命周期，导致错误失败
4. 前端阶段链路没有展示真实工作流，只展示了压缩后的近似过程

本轮要解决的核心问题是：

- 把“任务状态”与“控制面观察状态”区分开
- 把“轻量粗筛单位”与“下游深度分析单位”区分开
- 用“混合窗口”而不是“整条截断流”承接粗筛后工作流

## Non-Goals

- 不重训或替换现有 `SVM` 模型
- 不修改 `central-agent` 的事件/案件核心存储协议
- 不引入 Kafka、Redis Stream、RabbitMQ 等外部流式基础设施
- 不把整个检测系统重写为全新的流处理框架
- 不在本轮引入多 edge 新部署模式
- 不重新设计整个 console 页面信息架构

## Design Principles

### 1. Streaming Semantics In Simulation

仿真态必须遵循真实流式处理语义，不能继续以“整份 pcap 先跑完，再一次性交给后续阶段”的方式伪装在线处理。

### 2. Different Stages Need Different Units

`SVM` 粗筛的输入单位应是轻量流草图，而下游深度分析的输入单位应是混合窗口重组后的可疑流量片段，二者不能复用同一个对象定义。

### 3. Slow Is Not Failed

长耗时任务应先表现为 `active` 或 `stalled`，只有真实错误、显式取消、或超出硬超时且无推进迹象时才判为 `failed`。

### 4. Real Progress Over Cosmetic Progress

前端进度必须来自后端真实计数器和阶段推进，不再允许 `svm_filtering -> 50%`、`llm_inference -> 75%` 这种固定映射值。

### 5. Bounded Deep Analysis

深度分析必须受到窗口队列、并发上限、升级门槛和合并规则控制，不能让高可疑样本一次性将几千个单元压入 LLM 阶段。

## Scope

## In Scope

- `edge-agent` 中的流式工作流切分、窗口重组、阶段进度与任务状态模型
- `console/backend` 中的任务生命周期同步、状态透传、慢任务语义和轮询逻辑
- `console/frontend` 中的阶段链路展示、阶段内百分比与慢任务提示
- 与上述改动直接相关的测试、验证脚本与设计文档

## Out of Scope

- `central-agent` 的数据模型重构
- `SVM` 重新训练、特征工程重做或阈值学习
- 多 edge 广播模式的重新架构
- 完整事件流基础设施接入

## Functional Requirements

### FR1. Streaming-Style Processing In Development

开发态提交 `pcap` 后，系统必须以内部分段回放的方式推进任务，而不是只在整份文件全部处理完成后才进入下游阶段。

### FR2. Post-SVM Mixed Window Reassembly

`SVM` 命中的可疑流量必须按混合窗口规则封装为下游分析单元：

- `32` 个包封窗
- 或累计 `2` 秒封窗
- 或空闲 `1` 秒封窗
- 或遇到 `FIN/RST` 立即封窗

### FR3. Single Active Window Per Flow

同一条流在任一时刻只能有一个活跃窗口；上一个窗口封闭后，才能开启下一个窗口。

### FR4. Real Task Lifecycle

系统必须区分以下任务状态：

- `active`
- `stalled`
- `failed`
- `completed`

`console` 不能仅因本地轮询预算耗尽就把任务标记为 `failed`。

### FR5. Real Stage Progress

后端必须提供：

- `overall_progress`
- `stage_progress`
- `stage_counters`
- `last_progress_at`

前端必须基于这些字段展示真实阶段进度。

### FR6. Slow Task Visibility

当某阶段长时间无推进但处理线程仍存活时，任务应进入 `stalled` 或“阶段耗时偏长”态，而不是直接失败。

### FR7. Deep Analysis Backpressure

深度分析必须具备：

- 窗口排队
- 并发上限
- 排队数量可见
- 邻近窗口合并能力
- 低置信命中的升级门槛

### FR8. Tinba Regression Must Not Fake-Fail

使用 `Tinba.pcap` 验证时，不得再出现“前端先失败，但后端还在继续处理”的行为。

## Technical Design

## Workflow Model

新的工作流拆分为 6 个真实阶段：

1. `packet_intake`
   负责流量接入与仿真态回放推进。

2. `flow_sketch`
   负责轻量流草图归并，仅维护粗筛所需统计信息，不做深度上下文补全。

3. `svm_prefilter`
   负责对流草图执行粗筛，尽可能丢弃明显正常流量。

4. `windowed_reassembly`
   负责将粗筛命中的流量按混合窗口规则封装为分析单元。

5. `deep_analysis`
   负责对窗口单元执行 Token 化、上下文补全、LLM 推理和标签归一。

6. `archive_report`
   负责结果汇总、归档、中心上报与任务收尾。

这 6 段是对当前“流重组 / SVM / LLM”压缩展示的展开。它们分别对应不同的数据单位和不同的资源成本。

## Data Units

### Flow Sketch

`Flow Sketch` 是粗筛阶段的输入单位，只保留轻量统计信息：

- `task_id`
- `flow_key`
- `first_seen_at`
- `last_seen_at`
- `packet_count`
- `byte_count`
- `feature_vector`
- `last_packet_flags`

它不承担下游语义分析职责，不需要保存完整深度上下文。

### Suspicious Window

`Suspicious Window` 是深度分析阶段的输入单位，包含：

- `window_id`
- `task_id`
- `flow_key`
- `packet_count`
- `byte_count`
- `started_at`
- `last_seen_at`
- `close_reason`
- `payload_preview`
- `five_tuple`
- `window_progress`

其中 `close_reason` 只允许以下取值：

- `packet_limit`
- `time_limit`
- `idle_timeout`
- `flow_closed`

### Task Aggregate

任务聚合器负责汇总以下指标：

- `packets_ingested`
- `flows_sketch_built`
- `flows_prefiltered`
- `flows_marked_normal`
- `flows_marked_suspicious`
- `windows_opened`
- `windows_queued`
- `windows_inflight`
- `windows_completed`
- `threats_generated`
- `incidents_generated`

这些计数器将作为前端阶段百分比与阶段卡片说明的基础。

## Mixed Window Rules

默认混合窗口参数如下：

- `32` 个包
- `2` 秒累计时长
- `1` 秒空闲超时
- `FIN/RST` 立即封窗

设计理由：

- `32` 个包足以保留恶意行为片段上下文，又不会让单个窗口膨胀过大
- `2` 秒窗口可以兼顾仿真态和真实流式场景的响应性
- `1` 秒空闲超时能及时释放低活跃流的挂起窗口
- `FIN/RST` 能在会话关闭时立即封存可疑上下文

这些参数应先在 `edge-agent` 内部作为配置项引入，但默认值在本轮设计中固定为以上组合。

## Task Lifecycle

### States

新的任务生命周期定义为：

- `active`
  任务仍在运行，且最近存在阶段推进

- `stalled`
  任务未失败，但某阶段在软超时内无推进

- `failed`
  任务发生真实错误、被显式取消、或超过硬超时且无推进迹象

- `completed`
  所有窗口分析完成并已完成归档收尾

### Timeouts

采用双层超时模型：

- 阶段软超时
  仅触发 `stalled`

- 任务硬超时
  仅在确认任务无推进、无存活迹象、或执行面明确失败时触发 `failed`

`console/backend` 不再把自身轮询次数上限当成任务失败条件。它只负责观察和透传状态，不负责凭空宣告失败。

## Console Backend

### Edge-Agent As Source Of Truth

`console/backend` 中的任务状态应以 `edge-agent` 返回的生命周期和进度字段为准：

- 不再用固定阶段映射覆盖真实 `progress`
- 不再在执行面仍活跃时提前写 `failed`
- 保留“最近推进时间”以区分 `active` 和 `stalled`

### Polling Behavior

轮询逻辑应改为：

- 正常情况下持续透传 `stage_progress` 与 `stage_counters`
- 当软超时内无推进时，写入 `stalled` 或“当前阶段耗时偏长”
- 只有在 `edge-agent` 明确失败、请求不可达且超过硬超时、或任务被取消时才写入 `failed`

### Result Completion Contract

`console/backend` 只有在 `edge-agent` 返回终态 `completed`，并且 `result` 可读取时，才允许对外暴露 `completed`。

## Edge-Agent

### Execution Split

`edge-agent` 的当前 `run_detection_pipeline()` 需要由“单一大循环”拆成以下责任区：

- 流量摄取与回放推进
- 轻量流草图构建
- `SVM` 粗筛
- 窗口管理器
- 深度分析调度器
- 结果汇总器

### Window Queue

粗筛命中的窗口单元先进入队列，而不是立即调用模型服务。队列需要支持：

- 等待队列长度统计
- 正在分析数量统计
- 窗口取消
- 窗口完成回写

### Deep Analysis Concurrency

深度分析必须设置固定并发上限，例如 `2` 到 `4` 个窗口同时执行。默认实现以保守上限优先，先解决状态可信与资源失控问题。

### Merge And Promotion

为减少 Tinba 这类样本的窗口爆炸，需要支持两类收敛策略：

- 邻近窗口合并
  同一流相邻可疑窗口、且时间连续时，允许在进入深度分析前合并

- 升级门槛
  低置信粗筛命中不应自动进入深度分析；可要求连续多个窗口命中或达到更高粗筛置信再升级

本轮不引入复杂学习逻辑，只引入明确的可配置规则。

## Frontend

### Stage Cards

前端阶段展示改为 6 段卡片，每段显示：

- 阶段名
- 阶段说明
- 当前状态
- 阶段百分比
- 阶段关键计数器

### Progress Fields

前端必须同时展示：

- 总体进度 `overall_progress`
- 当前阶段进度 `stage_progress`
- 当前阶段计数器，例如 `340 / 500`

### Slow Task Experience

当任务为 `stalled` 时，前端不显示“任务失败”，而显示：

- `当前阶段耗时偏长`
- `最近阶段无新推进`
- 当前阶段计数器
- 如有排队，则显示 `等待分析窗口数`

### Failure Experience

真正失败时，前端必须保留明确错误原因，例如：

- `edge-agent request failed`
- `SVM service timeout`
- `model service unavailable`
- `task hard timeout exceeded`

## Testing Strategy

### Backend Tests

新增或更新以下测试：

- `console` 在 `edge-agent` 仍为 `active` 时不能提前写 `failed`
- `console` 在软超时下应写 `stalled` 而不是 `failed`
- `edge-agent` 能按默认混合窗口参数封窗
- 同一条流任一时刻只能存在一个活跃窗口
- 深度分析队列遵守并发上限
- 邻近窗口合并与升级门槛规则生效

### Frontend Tests

新增或更新以下测试：

- 前端显示真实 `stage_progress`，不再依赖固定常量
- `stalled` 状态显示“耗时偏长”而非失败
- 各阶段卡片显示对应计数器
- Tinba 回归场景中，状态从 `active`/`stalled` 正确过渡，不出现假失败

### End-to-End Validation

至少执行以下端到端验证：

1. 开发环境启动
2. 提交 `Tinba.pcap`
3. 观察任务先后进入 `flow_sketch -> svm_prefilter -> windowed_reassembly -> deep_analysis`
4. 确认前端不出现提前 `failed`
5. 若耗时长，状态应变为 `stalled` 或“当前阶段耗时偏长”
6. 当任务真正完成时，前后端终态一致

## Migration Plan Boundary

为控制本轮变更风险，实施顺序固定为：

1. 先改 `console/backend` 生命周期同步，修正“轮询超时即失败”
2. 再让 `edge-agent` 透传真实进度与阶段计数器
3. 再修改前端阶段展示
4. 再落地粗筛后混合窗口重组
5. 最后补并发上限、合并和升级门槛

任何顺序反转都会增加调试复杂度，因为一旦先改窗口化执行而不先修状态语义，仍然会被“假失败”掩盖真实行为。

## Risks

- 当前 `SVM` 模型与新工作流单位不完全匹配，窗口化后仍可能需要后续调参
- 若深度分析并发上限过低，任务完成时间仍可能较长，但这是“慢而可信”，优先于“快而失真”
- 若窗口合并规则过于激进，可能损失细粒度证据，需要后续基于真实样本微调

## Success Criteria

当以下条件全部满足时，本轮设计视为成功：

- `Tinba.pcap` 不再出现“前端已失败、后端仍运行”的状态错位
- 前端显示真实阶段与真实阶段内百分比
- `SVM` 粗筛后的下游输入单位变为混合窗口，而不是整条截断流
- 慢任务以 `active` / `stalled` 体现，而不被错误宣告失败
- 系统可以在不引入外部消息队列的前提下，以仿真态实现流式窗口工作流
