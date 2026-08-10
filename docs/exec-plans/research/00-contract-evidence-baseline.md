---
name: ms00-contract-evidence-research
description: MS-00 领域契约、证据资产与机械边界的 bounded JIT Research
type: research
status: resolved
updated_at: 2026-08-05
---

# MS-00 Research Artifact

## 决策问题

在不改变生产行为的前提下，MS-00 应固化哪些跨 Milestone 稳定语义、评估资产和机械边界，才能让 MS-01 之后的效果声明可比较、可审计且不可越级？

## 决策影响

研究结果将约束首份 Development Spec 的范围、兼容策略、System Scenario v0、基线报告和验收门。研究不授权代码实现。

## 已确认约束

- Current Truth 与 Accepted Target 必须分离；
- 领域目标链为 Observation → Signal → Event → Case → Incident → Action/Outcome；
- Edge 当前 `Incident` 将兼容迁移为目标 `Event`；
- Model Label、Signal Claim、Incident Classification 分层；
- 原始流量不进入 Central 或外部 LLM；
- Edge 效果先于 Central agentic；真实环境缺失形成 Evidence Debt；
- 证据等级不得越级，失败和未知不得伪装成安全结论。

## 研究分支

### A. 领域与迁移事实

定位当前对象、字段、状态机、API、数据库和 UI 对 `incident/event/case/correlation/action` 的真实使用；给出 Target 迁移冲突、兼容面和不可提前冻结项。

### B. 数据、评估与 System Scenario

审计现有训练/测试数据来源、切分、TrafficLLM 资产、模型指标、服务测试和可复用流量样本；判断 System Scenario v0 能证明什么、不能证明什么，并提出最小基线矩阵。

### C. 边界与机械保护

审计 raw-traffic、外部 LLM、Edge 离线闭环、失败/弃权、跨服务契约和验证入口的实际保护；区分已机械执行、仅文档声明和完全缺失。

## 证据规则

- 本地事实必须给出文件、符号/字段或测试引用；代码定位优先 CodeGraph；
- 外部结论只使用已打开的一手来源，并注明版本/适用范围；
- 搜索摘要、旧比赛材料、`.zread` 或计划描述不能替代当前实现证据；
- 明确区分 fact、inference、recommendation、unknown；
- 发现超出 MS-00 的实现问题只登记，不扩张研究范围。

## Research Artifact 要求

每个分支返回：

1. 已确认事实与精确引用；
2. 与目标决策的冲突/兼容关系；
3. 支持与反对某项迁移的证据；
4. 需要进入 Development Spec 的约束；
5. Evidence Debt、未知和停止条件；
6. 不超过 10 项的优先建议。

## Research → Spec 门

- 三个分支的关键事实经 Lead 抽查成立；
- 当前 schema/行为与目标语义的冲突面可枚举；
- System Scenario v0 与当前基线可执行或明确受阻；
- 机械保护清单有 owner、验证方式和非目标；
- 不存在会改变 MS-00 边界但仍未调查的高影响未知。

## 研究来源与复核

2026-08-05，Lead 将三个低耦合分支分别交给只读 subagent，均使用 `opencode-go/deepseek-v4-flash` 与 `reasoning_effort=max`：

- A：领域对象、持久化、API、状态与 UI 迁移面；
- B：数据、训练、评估资产与 System Scenario；
- C：raw-traffic、LLM 出境、离线闭环、失败语义和机械保护。

subagent 未修改文件、未运行测试。Lead 通过 CodeGraph 和本地文件抽查了 event 粒度、自动合案、action 时间字段、raw-field 校验、LLM 出境、训练 manifest、preflight 路径和模型工件跟踪状态。下文只保留经抽查成立且会改变 MS-00 决策的事实。

## A. 领域与迁移结论

### 当前事实

- Edge `Incident` 是按标签和目标端聚合多个 threat 的展示/行为对象，见 `services/edge-agent/app/incident_aggregator.py:19`。
- 每个检测任务当前只由 `attach_central_reporting` 构造一个 event package；`build_event_package` 以 `threats[0]` 为主体，并从关联 incident 提取 `local_context`，见 `services/edge-agent/app/main.py:395`、`services/edge-agent/app/report_mapper.py:202`。
- Central 持久化 `cases`、`case_events`、`case_timeline`、`case_actions`、`corrections` 和 `case_relations`；`cases.status` 是无数据库约束的自由字符串，见 `services/central-agent/app/storage.py:21`。
- 当前 Case 状态至少出现 `new`、`resolved`、`merged`、`needs_human_review` 和 `dismissed`；这只是当前行为基线，不是目标状态机。
- assignment 与后台 cross-edge correlation 都可以合案；后者按跨 edge 的共同 `dst_ip` 直接调用 `merge_case_into`，见 `services/central-agent/app/cross_edge_correlator.py:57`。
- Central 可派发 `increase_observation`、`track_entity`；Edge 还接受 `extend_window`、`raise_priority`。动作词汇存在“Edge 超集”，不是一个完整 Policy/Outcome 模型。
- 后端 action 字段为 `ack_at`，前端类型和 `CaseActionLedger` 使用 `acknowledged_at`；console backend 原样透传，无字段适配。该漂移会让确认时间显示为未记录。

### 迁移判断

- 不能把当前 Edge `Incident` 机械改名为目标 `Event`。当前 incident 是多 threat 聚合，当前 event 是任务级单主 threat；两者 ID、粒度和引用关系不同。
- `Observation`、类型化 `Signal`、高精度 `Incident`、`Outcome` 和 Resolution Policy 当前均无完整领域对象。MS-00 只能定义稳定语义边界和兼容责任，不能提前冻结字段。
- 当前自动合案、目标 Case 状态机、Event 身份规则、Signal calibration 和分级动作授权分别属于 MS-02/MS-03 之后的实现决策。
- MS-00 可以稳定保护：当前 event package shape、409 幂等、结构化补证等级、Case/action 当前行为基线、标签 provenance 和跨前后端词汇同步机制。

## B. 数据、评估与场景结论

### 当前事实

- TrafficLLM 数据镜像位于 `training/trafficllm_raw_data/TrafficLLM_Datasets/`，被 Git 忽略；上游 train/test 的 capture/session 隔离方法在本地没有证据。
- 当前 `dataset_plan.json` 对同名家族存在跨数据集标签冲突：Virut/Neris 在 USTC-TFC2016 映射为 `Malware`，在 ISCX-Botnet2014 映射为 `C2`。
- 已有全量 manifest 记录 `Suspicious=47500`、`C2=23750`，但当前 source plan 把 DoHBrw malicious 映射为 `C2`，并包含 DAPT 数据。现有 manifest 无法由当前配置解释，见 `training/tanwei-adapter-tran-log/processed_data/manifest.json` 与 `training/adapter_pipeline/configs/trafficllm_sources.json`。
- SVM 训练采用行级随机切分；没有 capture/session 隔离证据。`svm_model.pkl` 被 `.gitignore` 排除，当前 metadata/scaler 不能单独证明模型可重建。
- 全量 adapter run 使用 `--disable-eval`，`trainer_state.json` 没有 best metric 或 eval history；仓库内评估报告目录没有可用 LLM baseline 报告。
- 2026-08-10 目录治理已删除绑定旧 Qwen/stage1 的 local smoke preflight；当前仅保留 `training/adapter_pipeline/configs/local_preflight.json` 作为小样本数据管线输入，MiniCPM5 无 optimizer preflight 尚未实施。
- `Gmail.pcap`、`Miuref_0.05.pcap`、`Tinba.pcap` 均属于当前训练标签计划中的家族。它们可以验证链路 mechanics，不能证明跨家族泛化或真实环境效果。
- `scripts/test.ps1` 覆盖代码与前端验证，但不运行模型评估或完整 System Scenario。

### 证据含义

- 现有模型数值最多是同源数据集上的历史结果；不能晋升为 Lab-Generalized、Scenario-Validated 或真实环境声明。
- demo pcap 只能形成 `Mechanics-Only` 证据。
- MS-00 必须先定义数据 snapshot、label mapping、模型/配置/hash、切分等级和评估报告 schema，后续任何效果声明都引用不可变工件。
- Scan/DDoS 没有对应训练证据时只能记为 unsupported/unknown，不得补造能力声明。

## C. 边界与机械保护结论

| 边界 | 当前等级 | 证据与缺口 |
|---|---|---|
| raw/sensitive field ingest | 部分机械执行 | `validate_structured_intel` 递归拒绝归一化 deny-list 键名，见 `services/central-agent/app/security.py:32`；没有内容级、大小或嵌套深度约束 |
| 外部 LLM 出境 | 部分机械执行 | chat 使用 compact summary；edge/network analyze 把已存 report 整块交给 runner，见 `services/central-agent/app/main.py:983`；依赖 ingest 安全，不是独立 egress allowlist |
| Edge 在 Central 不可用时闭环 | mock 级机械执行 | reporter 返回 `disabled/conflict/failed`，`meta.central_reporting` 保留状态，见 `services/edge-agent/app/central_reporter.py:53`、`services/edge-agent/app/main.py:395` |
| 失败/未知 | 部分机械执行 | parse failure 走 fail-closed `Suspicious`，但缺少独立 abstain/unknown 结论态；必须保留 parse provenance，不能只剩标签 |
| action 权限 | 部分机械执行 | intent/tool/action-type allowlist 已有；API 身份认证和分级 Policy 不在当前实现 |
| 重依赖边界 | 部分机械执行 | harness 测试扫描源码 import，不扫描 requirements/Dockerfile |
| 验证入口 | 本地机械执行 | `scripts/test.ps1` 覆盖主要服务和前端；仓库无 CI，保护依赖人工执行 |

`Suspicious` 本身不是安全结论，因此 fail-closed 方向与全局不变量相容；真正缺口是“解析失败原因能否在后续 Event/Case 和指标中显式保留”。

## MS-00 稳定面

Development Spec 可以冻结以下跨 Milestone 约束：

1. Current Truth、当前行为基线、目标语义和效果声明必须分层记录。
2. Observation → Signal → Event → Case → Incident → Action/Outcome 是目标语言；MS-00 不创建尚不存在的生产对象。
3. Model raw label、guardrail/final label、behavior refined label、Central adjudication 必须保留 provenance，不能压成一个无来源标签。
4. event package 当前 shape、禁止 raw 字段、409 幂等、结构化 retrieval levels 和 Central 上报状态是兼容基线。
5. 数据、模型、配置、切分、label mapping、运行环境和评估报告必须通过 hash/版本绑定。
6. 证据等级必须随数据独立性和场景真实性晋升；demo mechanics 和同源数据结果不得越级。
7. System Scenario v0 必须不依赖外部 LLM/GPU，并显式报告 Central 不可用、forbidden field、重复 event 和字段漂移等失败面。

以下内容不可在 MS-00 冻结为目标实现：

- Event 的最终粒度、ID 和多 Event 生成；
- 类型化 Signal schema 与 calibration；
- 目标 Case/Incident 状态机和自动合案去留；
- A3/A4/A5 动作权限、Policy Engine 和 Outcome；
- 在线学习、模型自动晋升或生产模型更新；
- 真实环境效果、Scan/DDoS 覆盖或跨数据集泛化声明。

## System Scenario v0 最小矩阵

| ID | 场景 | 可证明 | 不能证明 | 运行依赖 |
|---|---|---|---|---|
| SS0-A | 用合成 edge result 经过 `build_event_package`、Central schema/ingest、Case 查询和 action/correction 记录 | 当前跨服务契约、审计链、字段和失败状态可重复 | 模型效果、真实流量泛化 | Python 测试与临时 SQLite；不需要 GPU/LLM |
| SS0-B | 注入 forbidden nested key、重复 event、Central connection failure、LLM 未配置 | raw 键名保护、409/失败/降级语义 | 内容级泄漏防护、生产网络可靠性 | 单元/契约测试和 mock/本地拒绝连接 |
| SS0-C | 三个 demo pcap 的端到端回放 | pcap→检测→event/report→console mechanics、时延和调用数量 | 独立安全效果 | compose + 当前模型服务；样本同源，标为 Mechanics-Only |
| MB0-SVM | 绑定数据/配置/hash 后重放 SVM baseline | Dataset-Reproduced 指标与成本 | capture 隔离、跨分布泛化 | CPU、可重建模型工件 |
| MB0-LLM | base/adapter 在冻结 eval snapshot 上对照 | 同一 eval 集上的 label/parse/contract 指标 | 真实环境有效性 | GPU/vLLM；当前受报告和环境证据缺失阻塞 |

MS-00 的首个可重复 System Scenario 采用 SS0-A/SS0-B；SS0-C、MB0-SVM 和 MB0-LLM 是独立证据行，不能互相替代。

## Evidence Debt

- ED-00-01：TrafficLLM 上游 train/test 是否 capture/session 隔离未知。
- ED-00-02：当前 full manifest 与 dataset plan 不可重放，旧映射和 DAPT 缺失原因未知。
- ED-00-03：demo pcap 来源、capture 身份和与训练集重叠关系无 provenance 登记。
- ED-00-04：SVM/adapter 工件缺少完整不可变 ModelPackage 和可重放命令绑定。
- ED-00-05：当前没有 LLM baseline/eval 报告；真实环境证据为零。
- ED-00-06：raw-field 防护只按键名；`sanitized_snippets` 和 report→LLM 内容级边界未被独立约束。
- ED-00-07：assignment merge 与后台 cross-edge auto-merge 双路径的并发和历史污染未知。
- ED-00-08：action `ack_at`/`acknowledged_at` 漂移尚未修复。
- ED-00-09：本地机械保护未进入 CI。

## Research → Spec 决定

研究门通过，状态转为 `resolved`：

- 三个分支的关键事实已由 Lead 抽查；
- 当前 schema/行为与目标语义的冲突面已枚举；
- SS0-A/SS0-B 可在无 GPU/外部 LLM 条件下执行，其他证据行已明确依赖和阻塞；
- 机械保护已有 owner、当前 guard、缺口和验证方向；
- 高影响未知已被限制为 Evidence Debt 或后续 Milestone 的不可冻结面，不再改变 MS-00 边界。

该结论只允许起草 Development Spec，不代表 Spec 已批准，也不授权实现或产品代码修改。
