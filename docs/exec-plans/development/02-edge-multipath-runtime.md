---
name: ms02-edge-multipath-runtime-development
description: MS-02 Edge 多路径路由、Signal Fusion、审计采样、显式降级和兼容迁移实现草案
type: development-spec
status: draft
updated_at: 2026-08-10
---

# MS-02 Development Spec：Edge 多路径检测闭环

## 状态与授权

本 Spec 由已 resolved 的 [MS-02 Research Artifact](../research/02-edge-multipath-runtime.md) 约束。当前 MS-F0 获准实现本 Spec 中不依赖模型的 pending bugfix、可靠性观测和公共基础；这不把本 Spec 或 MS-02 整体转为 `approved/active`。

当前 `draft` 只允许：

- 评审目标契约、迁移切口、测试矩阵和工作包；
- 在文档内预注册待测指标和决策；
- 修正 Research/Spec 的事实错误。

当前不允许：

- 将 [MS-02 Roadmap](../roadmaps/02-edge-multipath-runtime.md) 转为 `active`；
- 修改生产检测路径、API、跨服务契约、Console 类型或默认配置；
- 把未验收模型接入 Signal provider；
- 以“先做后补证”方式决定采样率、阈值、队列预算或 Event 粒度。

[MS-01](../roadmaps/01-edge-model-baseline.md) 当前因外部训练环境事实转为 `blocked`；[MS-F0](../roadmaps/f0-cross-roadmap-foundations.md)是唯一 active Milestone。只有 MS-01 Validation 通过、accepted ModelPackage 及其实测运行包络可用，并由 Lead 显式批准本 Spec 后，完整 MS-02 才能进入实施窗口。

## 前置阻塞

| Blocker | 需要的证据 | 解除条件 |
|---|---|---|
| B-02-01 ModelPackage | immutable manifest、base/adapter hash、受限输出合同、promotion/rejection 结论 | MS-01 Validation `passed`，且 candidate 或明确保留的 baseline 已形成 accepted ModelPackage；若两者都没有，重开本 Spec 的模型 provider 分支 |
| B-02-02 运行包络 | 本机 context/concurrency、p50/p95/p99、显存余量、timeout/failure 数据 | MS-01 G5 资源报告通过 |
| B-02-03 数值预算 | queue、audit、exploration、行为状态、资源/事件/人工复核预算 | shadow 前预注册，Lead 批准；不可看结果后修改 |
| B-02-04 高风险契约 | Event 兼容策略、degraded 建模、审计总体、Behavior 状态范围 | 本 Spec 决策逐项批准 |
| B-02-05 场景资产 | hard cascade 与 multipath 同输入 replay snapshot、gold/review 规则 | SS1 manifest/hash 可重放 |

B-02-01/02 未解除前，可以评审不依赖模型产物的接口和测试设计，但不能实施生产路径。

## 可验证结果

在不破坏 Edge 本地闭环、当前 EventPackageIn v1 和 raw-traffic 边界的前提下：

- 所有可评估 Observation 进入可计数、可抽样的路由总体；
- 五类 provider 产出语义独立的 typed Signal；
- 确定性 RoutePolicy 生成可解释 RouteDecision，任何单 Signal 不再拥有静默永久丢弃权；
- Behavior Aggregator 在 SVM 过滤前获得结构化观察；
- Fusion 保留支持、反对、冲突、缺失能力和证据引用，只决定 Edge Event admission；
- provider 故障、过载、TTL 和 Central 不可用都形成显式、可恢复、无伪 `Normal` 的结果；
- 独立审计采样可估计低成本路径遗漏风险；
- shadow/canary 证明覆盖收益、资源与运营负担在预注册预算内；
- 一键回滚到 MS-01 accepted Edge 基线或其 base-only 形态。

## 当前基线

- 当前 production path 是 `SVM prediction=1 -> window -> model -> non-Normal threat -> Incident` 硬级联。
- 不足 3 包的 flow 不进 SVM；SVM 阴性只增加 `normal_flows_dropped`，没有逐观察审计引用。
- Behavior Aggregator 当前位于模型精判之后，只看到非 Normal threats。
- scheduler 有 `_queue/_inflight/_pending_promotion`，但主循环不以 pending 为存活条件；低置信窗口存在无痕未消费路径。
- SVM/模型 provider 失败会让整个 task failed；队列无界且无过载合同。
- Central 上报失败不阻断本地终态，409 幂等和 raw 字段拒绝已存在；但无持久 outbox、延迟重放和进程重启恢复。
- 当前 Edge Incident 与 Central EventPackageIn 粒度不同；不能机械改名。

## 范围

### 包含

- pending promotion 回归门和 hard cascade shadow instrumentation；
- typed Signal、provider adapter、RoutePolicy、RouteDecision、FusionResult；
- 规则/IOC、廉价统计、Novelty/OOD、Behavior、ModelPackage 五类 provider；
- filter 前 Behavior Aggregator；
- 独立 audit sampler 与 review/replay 绑定；
- bounded priority queues、deadline、overload 和 per-provider degradation；
- EdgeEventCandidate 到当前 EventPackageIn v1 的兼容 adapter；
- typed EvidenceRequest/Response，含 fulfilled/rejected/deferred/expired；
- Central 上报 outbox、受限重试和 restart/replay；
- shadow、canary、cutover、rollback 与 SS1 Validation。

### 不包含

- MS-01 模型训练、数据修正、ModelPackage 生产或效果门；
- Central Case/Incident/Outcome/Policy Engine 重构；
- 让 Risk Router 或 Fusion 裁决最终安全真值；
- 用 LLM 生成热路径 RoutePolicy；
- 把所有观察送入高成本模型；
- 把缺少精判、provider 故障、过载、延期或过期写成 `Normal`；
- 向 Central 或外部 LLM 发送 raw pcap/payload/raw bytes/packet hex；
- 无版本迁移地重写 Event ID、409 幂等或历史数据。

## 不变量

1. Edge 在 Central 不可用时仍完成本地检测、结果归档和状态记录。
2. EventPackageIn v1 在兼容阶段保持 `extra=forbid`、raw deny-list、当前 `event_id` 与 409 幂等。
3. 七标签、fail-closed `Suspicious`、parse/guardrail provenance 保持成立。
4. 每个 Signal 的 score 只在自身 producer 语义和 calibration reference 内解释，不建立全局裸 confidence。
5. 任一清理/drop/defer 都有 RouteDecision、原因、计数和审计总体归属。
6. audit、高风险精判和探索队列资源隔离。
7. Current Truth 只在 Validation 通过后同步。

## 目标模块边界

```text
normalized Observation
  |-- rule/ioc provider ----------- Signal
  |-- cheap-score provider -------- Signal
  |-- novelty/ood provider -------- Signal
  |-- behavior aggregator --------- Signal
  `-- accepted model provider ----- Signal
                   |
          deterministic Risk Router
                   |
              RouteDecision
       / immediate / observe / explore
      / audit / model / degraded cleanup
                   |
             evidence-preserving Fusion
                   |
             EdgeEventCandidate
                   |
          EventPackageIn v1 adapter
                   |
       local archive + durable outbox
```

Router 分配路径；Fusion 决定 Event admission；Central 后续能力负责跨 Event 关联和最终 Incident/Outcome。

## 目标对象合同

### ObservationRef

必须表达：稳定 subject、观察窗口、结构化 metadata/evidence reference、input completeness、expiry。raw 数据只能由 Edge 内部 TTL handle 引用，不进入跨服务对象。

### Signal

必须表达：

- `signal_id`、subject/window；
- claim 与 supporting/opposing direction；
- producer id/type/version；
- producer-specific score、score semantics、calibration ref；
- evidence refs、input completeness、limitations、expiry；
- 生成时 provider health。

禁止：无 producer 语义的 `confidence`、把 provider missing 当成低风险分数、把不同分数直接平均。

### RoutePolicy / RouteDecision

RoutePolicy 必须有稳定 id/version/hash、provider 开关、优先级、预算、deadline、audit/exploration 和 overload 规则。配置加载失败必须拒绝启动或回退到显式已知版本，不能静默使用部分配置。

RouteDecision 至少记录 policy ref、signal refs、chosen path set、priority、budget/deadline、audit inclusion、reason、degraded inputs 和 terminal disposition。相同输入、相同 policy、相同资源快照必须得到可重放结果。

### FusionResult / EdgeEventCandidate

FusionResult 保存 supporting、opposing、conflicting、missing/expired 信号集合和 admission reason。EdgeEventCandidate 保存 route/fusion/provenance/degradation 引用，经兼容 adapter 输出当前 wire 包。

Fusion 不生成 Central 最终结论，不覆盖原始 provider 判断。

### ProviderHealth / DegradationRecord

采用推荐但待批准的两层状态：

- per-provider：`available/degraded/unavailable/recovering`、reason、observed_at；
- task/result 汇总：能力缺失、受影响路径、是否得到部分结果、恢复/重试信息。

HTTP 503 仍可保留为 provider 调用错误合同；变化发生在 Edge orchestration：单 provider 故障默认不再等于整 task 无结果。若所有有效路径都不可用，task 必须显式失败或 abstain，不能完成为 Normal。

### AuditSample

必须独立记录 sampling policy/version/seed、stratum、RouteDecision ref、snapshot/hash、review path、review outcome 和证据等级。审计 sample 不自动变成生产 Event。

### EvidenceRequest / Response

请求只允许已批准的结构化 level；必须携带 event/evidence ref、deadline/TTL 和资源预算。响应状态至少区分 fulfilled、rejected、deferred、expired，并说明 completeness/reason。继续禁止 raw 跨边界。

## 兼容策略

### Event 与 Incident

本 draft 推荐：MS-02 不改变 EventPackageIn v1 的 wire 粒度和 ID 语义。内部 `EdgeEventCandidate` 通过 adapter 输出 v1；现有 Edge Incident 聚合和 Console 字段并存。

删除兼容层前必须同时满足：

- 目标 Event schema 获批；
- Edge/Central/Console 跨服务契约测试通过；
- 固定历史 snapshot replay 一致；
- 409 幂等、检索 handle 和归档迁移演练通过；
- Current Truth 同步完成。

### 统计字段

保留当前统计字段，并新增而不覆盖语义：Observation 总体、per-route counts、audit counts、provider health、queue watermarks、degraded/abstained/expired。旧 `normal_flows_dropped` 在兼容期仅表示旧硬级联分支计数，不得被重新解释为最终安全结论。

### Provider 接口

SVM `/api/classify` 和模型 `/v1/chat/completions` 先由 adapter 包装，不在第一切口修改服务 wire contract。`boundary_recall`、`svm_score` 等已有返回/目标字段要进入 provenance，但缺失时显式标记 incomplete。

## 路由与资源策略

### 逻辑路径

- immediate high-precision event candidate；
- model deep analysis；
- continue behavior aggregation；
- novelty/exploration queue；
- independent audit sample；
- explicit degraded/deferred/expired cleanup。

一个 RouteDecision 可以选择多个受预算约束的路径。所有路径必须 bounded；队列满不能隐式吞掉对象。

### 预算隔离

至少分为 high-risk、audit、exploration 三类预算。每类记录 capacity、inflight、queued、deadline misses、defer/drop/retry counts。具体容量在 B-02-03 解除时预注册。

高风险路径不可被 audit/exploration 完全挤占；audit 也必须保留最低预算，否则无法持续估计遗漏。

### 过载

按版本化 RoutePolicy 选择：降级到廉价信号、继续行为观察、延期、过期清理或保留审计引用。每种结果都生成可观察 disposition；禁止伪 Normal。

## Behavior Aggregator

- 在 SVM 过滤前消费 normalized Observation；
- 只形成 Edge 本地实体/窗口 Signal，跨 Edge 长期关联留给 Central；
- 状态必须有 entity key、window、TTL、内存上限和 eviction reason；
- draft 推荐先采用 bounded in-memory + 可重放输入，不在首版引入跨任务持久行为画像；
- C2/Scan 等现有规则可作为 provider 起点，但必须证明它们看到未进模型的观察；
- 所有窗口/阈值通过配置和 policy 版本记录，等待 shadow 实测。

## Novelty/OOD

首版只冻结 provider contract，不锁定算法。候选可以使用廉价特征距离、SVM margin/boundary 信息或 disagreement，但必须：

- 声明训练/参考分布；
- 输出 producer-specific semantics；
- 不把 OOD score 等同恶意概率；
- 支持 shadow 禁用和单 provider 回滚；
- 通过已知分布、分布外、缺特征和漂移场景测试。

## 审计与评估

### 总体和估计

按 RouteDecision 出口建立分层总体；固定 seed、policy version 和 snapshot hash。每层记录 `N/n/k`、加权遗漏估计和区间。gold 不足时明确标成伪金标准或人工复核，不提升证据等级。

### 指标族

| 族 | 指标 |
|---|---|
| 覆盖 | hard-cascade-only、multipath-only、共同 Event；per-provider 新增发现；审计遗漏率及区间 |
| 契约 | Signal/Event/EvidenceRequest contract pass；parse failure；missing provenance；raw deny-list |
| 延迟 | route/fusion/model/end-to-end p50/p95/p99；queue wait 与 deadline miss |
| 资源 | CPU、RAM、磁盘、模型显存、queue watermark、outbox backlog、每路径调用数 |
| 稳定性 | provider failure、overload、TTL、restart/replay、Central disconnect/recovery |
| 运营 | Event 数、人工复核量、FP、abstention/degraded 数、每新增有效 Event 成本 |

数值门在 candidate 结果产生前写入 Validation；本 draft 不伪造数字。

## 工作包

### WP0：基线缺陷与 shadow instrumentation

本 WP 中 pending 缺陷、数量守恒和现有路径观测由 [FND-01](f0-runtime-reliability.md)提前实施；完整 shadow routing、审计总体和新降级语义仍留在 MS-02。

目标：先让现有硬级联可测，不改变生产输出。

- 为 only-pending 与 mixed queue 添加管线级回归测试；
- 修复 pending promotion 不被主循环消费的问题；
- 建立不足 3 包、SVM 阴性、boundary recall、queued/pending/inflight 的结构化计数；
- 固定 hard cascade replay snapshot、输出 hash 和 legacy statistics；
- 新逻辑默认 shadow off，不改变 EventPackageIn。

完成门：所有提交窗口最终 analyzed、deferred、expired 或明确 dropped，数量守恒。

### WP1：typed Signal 与 provider adapters

- 建立 target-only internal schema 和序列化测试；
- 用 adapter 包装规则/IOC、SVM 和 accepted ModelPackage；
- provenance 完整记录 `svm_score/boundary_recall/rule_hits`，缺失为 incomplete；
- 无 accepted ModelPackage 时 model provider 必须 disabled/unavailable，不能加载未验收权重。

完成门：不同 provider 分数不被误比较，missing/failure/expiry 可机械发现。

### WP2：Behavior 与 Novelty/OOD

- 将结构化 Observation fan-out 放在 SVM 决策前；
- 实现 bounded Behavior Aggregator provider；
- 实现可插拔 Novelty/OOD provider baseline；
- 验证未进入模型的观察仍可形成行为/OOD Signal。

完成门：过滤前场景覆盖成立，状态 eviction/TTL 有审计记录。

### WP3：Risk Router、RoutePolicy 与 bounded queues

- 确定性 RoutePolicy loader、version/hash 和 schema；
- RouteDecision state machine；
- high-risk/audit/exploration 独立预算；
- bounded queues、deadline、defer/drop/expire 和 provider 开关；
- policy replay 与错误配置 fail-safe。

完成门：相同输入可重放；队列满、provider disabled 和资源不足无静默丢失。

### WP4：Signal Fusion 与 Event v1 兼容

- 保留 supporting/opposing/conflicting/missing 信号；
- 只作 Event admission，不输出 Central 最终真值；
- EdgeEventCandidate -> EventPackageIn v1 adapter；
- 保持 event_id、409、Incident/Console 和历史归档兼容。

完成门：分歧注入与历史 replay 通过，wire 兼容不变。

### WP5：显式降级与 EvidenceRequest

- per-provider health + task/result degradation summary；
- SVM/模型故障后的部分结果、abstention 和恢复；
- typed EvidenceRequest/Response 的拒绝、延期、过期、资源和隐私策略；
- 未完成精判不变成 Normal。

完成门：故障注入矩阵无伪 Normal，raw 边界测试继续通过。

### WP6：outbox、重启恢复与资源上限

- 本地持久 outbox、有限重试、退避、磁盘上限和 poison item 处理；
- Central 恢复后的幂等重放；
- Evidence TTL 与 outbox 引用一致；
- 进程重启恢复 RouteDecision、Event 和上报状态所需的最小 checkpoint。

完成门：Central 断连/恢复和 restart/replay 场景通过，无重复写和无界 backlog。

### WP7：shadow、canary、cutover 与 Validation

- hard cascade 与 multipath 同输入 shadow；
- 独立 audit review 与遗漏估计；
- 单 Edge/受限流量 canary；
- provider failure、overload、TTL、Central disconnect、restart 和 replay；
- RoutePolicy/单 provider/ModelPackage rollback 演练；
- 运行全量入口并生成 SS1 机器可读报告；
- Validation 通过后同步 Current Truth。

完成门：Roadmap 全部退出门有直接证据；否则记录 rejected/blocked 结果，不粉饰。

## 实施顺序与依赖

```text
MS-01 accepted ModelPackage + B-02-03/04/05 approved
  -> WP0
  -> WP1
  -> WP2 + WP3
  -> WP4
  -> WP5
  -> WP6
  -> WP7 shadow
  -> canary
  -> cutover or rollback
```

WP0 的 pending defect 可以被单独提取为当前 bugfix，但本 Spec 不构成该授权。

## 验证矩阵

| 层级 | 必测项 | 证据 |
|---|---|---|
| unit | schema、score semantics、policy determinism、queue conservation、TTL/eviction、fusion conflict | targeted pytest |
| service | SVM/model adapter、provider health、partial result、Event v1 adapter、outbox replay | Edge/Central service tests |
| contract | raw deny-list、extra=forbid、409、EvidenceRequest 状态、Console compatibility | root contract tests |
| scenario | only-pending、SVM negative audit、short flow、provider failure、queue full、Central down/recovery、restart | SS1 machine report |
| comparative | hard cascade vs multipath coverage/latency/resource/ops burden | fixed replay + shadow report |
| acceptance | MS-01 package binding、rollback、full repository entrypoint | Validation artifact |

实施时优先运行局部测试，完成声明前运行：

```powershell
.\scripts\test.ps1
```

没有现场或真实 shadow 证据时，不得宣称 `Shadow-Validated` 或 `Field-Observed`。

## Rollback

- RoutePolicy 指向上一 accepted version；
- 独立禁用 rule/SVM/OOD/behavior/model provider；
- Event v1 adapter 保持稳定；
- model adapter 回到 MS-01 accepted/base-only；
- 停止 canary 后恢复 hard cascade 生产输出，但保留 shadow/audit 证据；
- outbox 只做幂等排空，不因回滚重复上报；
- 回滚后的 degraded、drop 和 replay 结果继续可审计。

## Approval Blockers 与推荐决策

这些是高风险设计，必须由 Lead 逐项确认；推荐值不是已批准事实。

| ID | 问题 | 推荐 |
|---|---|---|
| D2-01 | MS-02 是否改变 wire Event 粒度 | 否；内部 candidate + EventPackageIn v1 adapter，目标 Event 破坏性迁移另行版本化 |
| D2-02 | 审计总体按什么计数 | 按 RouteDecision 出口分层，保留 flow/窗口/实体维度；采样预算独立 |
| D2-03 | degraded 如何建模 | per-provider health + task/result 汇总；不只塞一个自由文本 meta |
| D2-04 | Behavior 是否首版持久化 | bounded in-memory + 可重放输入；跨任务长期画像留给 Central，除非场景证明必须 checkpoint |
| D2-05 | EvidenceRequest 预算 | 每请求 TTL/deadline/resource budget，显式 rejected/deferred/expired |
| D2-06 | 兼容层何时删除 | 目标契约、跨服务测试、历史 replay、409/检索/归档迁移全部通过后 |

## 完成条件

- 所有 Blocker 已解除，决策有 owner/date/evidence；
- WP0-WP7 的代码、测试、文档和机器报告完成；
- 所有 Observation/窗口在数量上守恒，无静默未消费对象；
- provider 故障和过载无伪 Normal，本地闭环成立；
- 审计遗漏估计、覆盖收益、资源和运营负担通过预注册门；
- EventPackageIn v1、409、raw 边界和历史 replay 兼容；
- rollback 演练通过；
- `scripts/test.ps1` 通过；
- Validation `passed` 后才同步 Edge/Event/EvidenceRequest Current Truth 并关闭 Milestone。

## Decision Log

| 日期 | 决定 | 状态 |
|---|---|---|
| 2026-08-10 | 原决定：MS-01 继续唯一 active；MS-02 只做前瞻 Research + draft Spec | superseded by MS-F0 sequencing decision |
| 2026-08-10 | MS-01 因外部环境事实转 blocked；MS-F0 只实施本 Spec 的 pending 修复、可靠性观测和公共基础 | accepted for foundation execution |
| 2026-08-10 | 不把 MS-01 未完成误写为已通过，所有 ModelPackage/资源门保持 blocked-on-MS-01 | accepted for planning |
| 2026-08-10 | D2-01 至 D2-06 采用表中推荐方向 | pending Lead approval |
| 2026-08-10 | MS-02 代码实施与 Current Truth 修改 | not authorized |
