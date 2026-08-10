---
name: ms02-edge-multipath-runtime-research
description: MS-02 Edge 硬级联、多路径路由、审计采样、行为聚合和兼容迁移的 bounded JIT Research
type: research
status: resolved
updated_at: 2026-08-10
---

# MS-02 Research Artifact：Edge 多路径检测闭环

## 决策问题

在 MS-01 仍由用户手动探索训练环境、尚未交付 accepted ModelPackage 的情况下，哪些 MS-02 设计可以先收敛；又如何把当前 `SVM -> 模型 -> Incident/EventPackageIn` 硬级联迁移为保留证据、可审计、可降级、可回滚的多路径 Edge runtime，而不改写现有 Current Truth？

## 状态与证据边界

- 本工件是前瞻性 bounded JIT Research，不激活 MS-02，不授权修改生产检测路径。
- [MS-01](../roadmaps/01-edge-model-baseline.md) 当前因外部训练环境事实转为 `blocked`；[MS-F0](../roadmaps/f0-cross-roadmap-foundations.md)是唯一 active Milestone，只承接本研究中的 pending 修复、可靠性观测和公共基础。
- revision：`655eb133b863335f350023096558c5d6c704cf65`；observed_at：2026-08-10。
- 三个只读调查分支使用 `opencode-go/deepseek-v4-flash`、`reasoning_effort=max`，分别审计硬级联调用链、目标契约/迁移和验证/渐进上线。Lead 用 CodeGraph 与源码窄范围复核关键结论。
- 未运行 GPU、Docker、真实 pcap、现场 shadow 或完整测试入口；本文不能提供模型效果、现场漏报率或资源预算证据。
- MS-00 Validation 已通过，但证据等级为 `Mechanics-Only`；它没有创建生产 `Signal` schema，也没有改变当前 Event 粒度。

## 结论摘要

1. 当前 Edge 是硬级联：不足 3 包的 flow 不进 SVM；SVM 阴性只留下聚合计数；SVM 阳性才进入窗口和模型；行为聚合只看到模型精判后的非 `Normal` threat。
2. 当前存在独立于 MS-02 目标的真实缺陷：低于 `promotion_confidence` 的窗口进入 `_pending_promotion`，但主循环条件不包含 pending 数量；只剩 pending 时可无痕结束。该问题必须成为 MS-02 WP0 的首个回归门，是否提前按 bugfix 处理由 Lead 另行授权。
3. SVM 或模型 provider 不可用会使整个 task `failed`；Central 上报失败则已与本地终态解耦，但没有持久 outbox、重试或进程重启恢复点。
4. MS-02 可以先冻结内部对象职责、兼容边界、失败语义、审计统计口径和 shadow/canary 方法；算法、阈值、队列大小、采样率和成本门必须等待实测预注册。
5. 合格 ModelPackage 精判、校准引用、cutover 和回滚锚点依赖 MS-01。MS-02 Development Spec 可以是 `draft`，但不能进入 `approved/active` 或实施。

## A. 当前硬级联事实

### 主路径

```text
POST /api/detect
  -> task_manager 内存任务
  -> packet replay / batch pcap
  -> FlowSketchStore（至少 3 包）
  -> 32 维 SVM classify
     -> prediction=0：normal_flows_dropped 计数后终止该 flow 路径
     -> prediction=1：SuspiciousWindowManager
  -> DeepAnalysisScheduler
  -> classification model + parse + guardrails
     -> final_label=Normal：只计 llm_normal_windows
     -> 非 Normal：threats
  -> aggregate_incidents(threats)
  -> 本地结果 + best-effort Central report/event
```

代码锚点：

- `services/edge-agent/app/main.py:513`：`run_detection_pipeline`；
- `services/edge-agent/app/main.py:604`：3 包 prefilter 门；
- `services/edge-agent/app/main.py:649-670` 与 `919-960`：SVM 分支；
- `services/edge-agent/app/main.py:985-1083`：模型精判循环；
- `services/edge-agent/app/main.py:1102`：精判后 Incident 聚合；
- `services/edge-agent/app/central_reporter.py`：report/event best-effort 上报与 409 处理。

### 当前盲区与恢复能力

| 项 | 当前事实 | 工程影响 |
|---|---|---|
| 不足 3 包 flow | 不进入 SVM；只存在总体 flow/sketch 过程信息 | 无逐对象审计样本，短流风险不可估计 |
| SVM 阴性 | `normal_count += 1` 后不再进入窗口、行为或模型路径 | 有聚合统计，无逐观察证据、反事实样本或审计追踪 |
| pending promotion | `enqueue()` 写入 `_pending_promotion`；主循环只检查 queued/inflight | 只剩低置信窗口时不会触发 `start_available()`，可能静默丢失 |
| 行为聚合 | 只对模型输出的非 Normal threats 运行 | C2/Scan 等行为规则只看硬级联幸存者 |
| provider 故障 | SVM/模型超时或错误映射为 503，task 进入 failed | 没有 per-provider degraded、部分结果或恢复队列 |
| 资源过载 | scheduler 主队列和 pending 列表无界，无 drop/backpressure 合同 | 延迟和内存增长不可控，也无显式降级结果 |
| Central 故障 | 不改变本地完成态，写 `meta.central_reporting` | 本地闭环成立；但无持久 outbox/重试，证据 TTL 后不可补取 |
| 重启恢复 | task 与 EvidenceCache 都在内存；证据 TTL 默认 900 秒 | 进程重启后任务/证据状态丢失，只能重新提交输入 |

### 已有机械保护

- 七标签、parse failure fail-closed 到 `Suspicious`，并保留 `parse_status`、`final_reason` 和 guardrail provenance；
- Central 上报失败不改变 Edge 本地终态；
- EventPackageIn 拒绝 raw 字段、`extra=forbid`，重复 `event_id` 使用 409 幂等语义；
- 当前 `normal_flows_dropped`、`anomaly_flows_detected`、`svm_filter_rate`、`llm_windows_analyzed`、`llm_normal_windows` 等 Console/结果字段；
- SVM 32 维请求与 `prediction/label/confidence/latency_ms/boundary_recall` 响应；
- 当前 Edge Incident 聚合 ID 与 Central EventPackageIn v1 wire shape。

这些保护是迁移兼容基线，不代表目标多路径能力已经存在。

## B. 目标职责与不变量

### 五类 Signal provider

1. 规则/IOC：高精度匹配和可解释命中；
2. 廉价统计评分：当前 SVM 是首个实现，但 provider 可替换；
3. Novelty/OOD：只提供本参考系内的新颖度或分布外信号；
4. Behavior Aggregator：在过滤前消费广泛 Observation，形成 Edge 本地、窗口化行为 Signal；
5. 合格 Edge ModelPackage：受限 ModelPrediction，经 adapter/package 验收后才可进入生产路径。

任何单一 Signal 都没有静默永久丢弃权。低风险对象可以按显式 RoutePolicy 清理，但必须先进入总体计数和独立审计抽样总体。

### Risk Router

- 只分配资源与下一步路径，不判断“是否最终安全”；
- RoutePolicy 必须确定性、可解释、可版本化、可回滚；
- 学习模型只能提供输入 Signal，不能在热路径中生成路由政策；
- 高风险、审计和探索路径必须拥有相互隔离的预算，避免攻击流量耗尽全部精判容量；
- 每次 RouteDecision 必须记录 policy 版本、输入引用、选择路径、原因、预算结果和降级信息。

### Signal Fusion

- 保留 producer、版本、观察范围、支持/反对方向、证据引用、局限和不确定性；
- 不把异构 provider 分数做无语义的平均，也不创造全局裸 `confidence`；
- 只决定是否形成 Edge Event candidate 及其证据摘要，不输出最终 Incident Classification；
- 冲突必须可见，缺失的高成本分类不能被解释成 `Normal`。

### 数据与权限边界

- raw pcap、payload、raw bytes、完整 packet hex 或等价 raw 字段不进入 Central 或外部 LLM；
- raw 只在 Edge 按 TTL 和本地策略保留；审计记录保存结构化引用/hash，不复制 raw；
- EvidenceRequest 先经过 Edge 隐私、TTL 和资源策略；Edge 可以拒绝或延期；
- Central 只接收结构化摘要、证据引用和 completeness/degradation 状态；
- 防御动作仍走后续 ActionIntent/Policy Engine，不与 Risk Router 合并。

## C. 最小目标对象

以下是 target-only 字段族，不是当前生产 schema，也不授权立即写入 `docs/contracts/`。

| 对象 | 必要语义 |
|---|---|
| `ObservationRef` | subject、观察窗口、结构化证据引用、完整性、TTL/expiry；不含跨边界 raw |
| `Signal` | signal id、subject/window、Claim 与支持/反对方向、producer/version、evidence refs、producer-specific score semantics、calibration ref、input completeness、limitations、expiry |
| `RoutePolicy` | policy id/version/hash、provider 开关、预算与优先级规则、审计/探索规则、过载规则 |
| `RouteDecision` | decision id、policy ref、signal refs、chosen paths、priority/budget/deadline、audit inclusion、reason、degraded inputs |
| `FusionResult` | signal refs、支持/反对集合、冲突/缺失能力、Event admission、证据摘要 |
| `EdgeEventCandidate` | 稳定主体引用、fusion/route refs、结构化证据、degradation；通过兼容 adapter 输出当前 EventPackageIn v1 |
| `ProviderHealth` | provider/version、available/degraded/unavailable、reason、observed_at/recovery state |
| `AuditSample` | 独立 sample id、sampling-policy/version、stratum、RouteDecision ref、snapshot/hash、review outcome |
| `EvidenceRequest/Response` | typed level、event/evidence ref、TTL/deadline、预算；fulfilled/rejected/deferred/expired 和 completeness |

字段名、枚举和 JSON schema 在 Development Spec 批准后通过契约测试冻结；当前只冻结职责和不变量。

## D. Event/Incident 兼容迁移

当前 Edge `Incident` 是按 `(final_label, dst_ip, dst_port)` 聚合多个 threat 的本地展示对象；当前 Central `EventPackageIn` 是每个检测 task 的单主 threat 上报包。二者粒度不同，不能机械改名。

建议的 draft 决策：

1. MS-02 内部引入 `EdgeEventCandidate`，但 wire 侧继续输出 EventPackageIn v1；
2. 保留当前 `event_id` 构造、409 幂等、Incident 字段、Console 类型和历史归档；
3. 多路径先改变“哪些 Observation 可形成 candidate、证据如何汇集”，不在同一阶段破坏跨服务 Event 粒度；
4. 通过兼容 adapter 映射已有 `classification`、`svm_score`、`rule_hits`、行为摘要、retrieval handle 和 degradation；当前未填充字段必须按“缺失”处理，不能伪造；
5. 只有目标 Event 契约、跨服务测试和历史 replay 一致后，才能删除兼容层或降级旧 Incident 术语。

该选择在 Development Spec 中保持 `recommended/pending approval`；它不是 Current Truth。

## E. 审计采样与遗漏估计

审计采样器必须独立于 Risk Router 的业务决策，使用固定 seed、版本化策略和可重放 snapshot。最小方法：

1. 在 RouteDecision 出口建立总体，至少区分低成本终止、继续观察、探索、精判和过载降级；
2. 按协议、实体/flow 特征和低成本分数区间分层，采样率由预注册预算决定；
3. 审计样本进入独立 review queue，不自动污染生产 Event 数；
4. 对样本使用更强但明确声明偏差的复核路径或人工 gold；同源模型结果不能自动晋升证据等级；
5. 按层记录样本数、遗漏数、加权遗漏估计和置信区间；门槛必须在看结果前预注册；
6. `abstention`、`unsupported`、provider missing 和 expired 不得计作 `Normal`。

具体采样率、分层权重、复核容量和漏报预算没有现场数据，必须延迟到 shadow 前预注册。

## F. 必须延迟到实测的参数

- SVM threshold、`promotion_confidence` 与 `boundary_recall` 使用方式；
- OOD 方法、距离语义和 cutoff；
- Behavior Aggregator 实体范围、窗口、TTL、内存上限和是否需要跨 task checkpoint；
- Fusion admission 规则；
- audit sample rate、分层比例和人工复核预算；
- 高风险/审计/探索队列容量、deadline、drop/defer 规则；
- per-provider calibration；
- shadow/canary 时长、资源预算和现场收益门。

机制、统计口径和失败语义可以先设计；数值不得在观察结果后倒推。

## G. 验证与渐进上线研究结论

### 无需 accepted ModelPackage 即可设计的部分

- typed Signal/RoutePolicy/RouteDecision/FusionResult 骨架；
- 规则/IOC、廉价评分、Novelty/OOD 和前置行为 provider 接口；
- 独立审计采样、统计口径和 replay binding；
- provider degradation、bounded queue、TTL、幂等和 Central 故障场景；
- EventPackageIn v1 兼容 adapter 与 typed EvidenceRequest 草案；
- hard cascade 与 multipath 的 shadow 比较框架。

### 被 MS-01 阻塞的门

- accepted ModelPackage manifest、base/adapter hash 和受限输出合同；
- 模型 producer 的 score/calibration reference；
- 本机实际 p50/p95/p99、显存余量、context/concurrency 和 failure envelope；
- adapter cutover、上一 accepted/base-only 回滚演练；
- 使用合格模型作为 audit 复核路径时的偏差和容量数据。

### Shadow -> Canary -> Cutover

| 阶段 | 必须证明 | 失败动作 |
|---|---|---|
| shadow | 同输入双跑；现有 hard cascade 输出不变；新增覆盖、冲突、审计遗漏、队列和资源均可度量 | 保持旧路径为唯一生产输出，修订 policy/契约 |
| canary | 单 Edge/受限份额；provider 故障、过载、TTL、Central 断连无伪 Normal；事件和人工负担在预算内 | 版本化 RoutePolicy 回退，禁用单 provider |
| cutover | MS-01 accepted ModelPackage、跨服务合同、SS1、全量入口和回滚演练全部通过 | 回到上一 Edge 基线或 base-only；记录 rejected candidate |

没有现场运行时，证据上限不能宣称 `Shadow-Validated` 或 `Field-Observed`。

## H. Evidence Debt

| ID | 缺口 | 关闭方式 |
|---|---|---|
| ED-02-01 | pending promotion 丢失尚无管线级回归测试 | WP0 增加只剩 pending 和 mixed queue 两种测试 |
| ED-02-02 | 不足 3 包与 SVM 阴性没有逐观察审计基线 | shadow instrumentation 生成可重放总体与计数 |
| ED-02-03 | `svm_score`、`rule_hits`、部分 evidence 字段读取但生产路径未完整写入 | schema/provenance 测试明确 missing 与 populated |
| ED-02-04 | provider 故障只有整 task failed | 故障注入证明 per-provider degradation 和部分结果 |
| ED-02-05 | 队列、采样和行为窗口无现场预算 | MS-01 完成后预注册并运行资源/场景实验 |
| ED-02-06 | 无持久 outbox、重启恢复和延迟上报证据 | restart/replay 场景与磁盘上限测试 |
| ED-02-07 | 内容级 DLP 仍未证明 | 延续 MS-00 ED-00-06，不因 typed EvidenceRequest 自动关闭 |
| ED-02-08 | Event 粒度与兼容层删除条件未获 Lead 批准 | 逐项评审 Development Spec 决策 |

## Research -> Spec 决定

现有事实足以编写 `draft` Development Spec，固定职责、兼容边界、工作包和验证方法。以下不成立：

- 不代表 MS-02 已激活；
- 不代表 MS-01 可以跳过验收；
- 不授权改生产代码或 Current Truth；
- 不允许填入尚未实测的数值门；
- 不允许把 MiniCPM5-1B 或任何 adapter 视为 accepted ModelPackage。

Development Spec 在 MS-01 Validation `passed`、accepted ModelPackage 可用且 Lead 逐项批准高风险决策前保持 `draft`。
