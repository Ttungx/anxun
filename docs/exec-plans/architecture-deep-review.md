---
name: architecture-deep-review
description: 探微上层架构深审、共同决策、研究缺口与目标路线的过程性单文件工作稿
type: decision-record
status: converged-draft
updated_at: 2026-08-12
---

# 探微上层架构深审工作稿

## 文档定位

本文保存探微系统架构、工程技术、系统哲学、agent、记忆、模型训练、评估和契约的阶段性研究结果。它回答一个主要问题：**探微应如何从当前 2.0.0 基线收敛为可验证的端云协同自主网络安全调查与响应系统？**

本文是过程性方案工作稿，不是当前实现说明，也不直接授权代码修改。文中“已确认决策”代表后续方案必须遵守的方向；“待研究”代表尚无足够证据，不能提前写入架构真源。方案收敛后，再将稳定内容拆分并晋升到 `docs/product`、`docs/architecture`、`docs/contracts`、`docs/operations` 和正式开发计划。

由于当前需要单文件持续积累，本文暂时不受“一文件不超过 160 行”的瘦身建议限制；进入开发前必须按文档职责拆分。

### 审视层级与止损规则

当前阶段只决定系统目标、责任边界、领域语义、架构关系、失败策略、证据标准和演进顺序。模型训练属于范围，但只讨论它在系统中的职责、方法保真、放行证据和版本治理。

LoRA rank、训练步数、具体脚本、服务参数、数据库字段和接口实现等内容延后进入开发文档。判断规则：若某项讨论不会改变产品承诺、架构边界、契约语义、风险承担或证据等级，则当前阶段停止下钻。

## 研究范围与证据来源

本轮优先研究上层文档，没有以大量实现代码反推系统哲学。主要输入包括：

- [用户视角 Wiki](../../.zread/wiki/index.md) 及定位、架构、检测、记忆、agent、纠错、训练和验证页面；
- Agent/LLM 真源：`docs/product`、`docs/architecture`、`docs/contracts`、`docs/exec-plans`、`docs/harness`、`docs/operations`；
- TrafficLLM [项目 Wiki](../../training/TrafficLLM/.zread/wiki/index.md) 与[完整论文](../../training/TrafficLLM/docs/TrafficLLM.md)；
- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) 及本地 JIT context 研究文章；
- [pi agent runtime](https://github.com/earendil-works/pi)、[CodeGraph](https://github.com/colbymchenry/codegraph) 和 [Anthropic multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)。

证据采用三个标签：

- **当前事实**：核心文档明确声明的当前基线；必要时未来需由实现和测试复核。
- **已确认决策**：本轮讨论已共同接受的目标方向。
- **待研究**：方向合理但缺少实验、现场数据或契约细化，不得宣称已经有效。

## 第一性原理

探微的价值不等于分类准确率。系统价值应理解为：

```text
安全风险降低
- 漏报损失
- 误报与人工成本
- 推理、部署和维护成本
- 延迟、故障和隐私风险
```

系统最终交付物不是标签，而是**在不确定性下形成的、带证据、可审计、可恢复、可采取有限行动的安全结论**。

由此得到五条基础原则：

1. 真实效果优先于模块完整、演示效果和历史 KPI。
2. 单流分类只是感知手段，Event、Case、Incident 才是业务对象。
3. Edge 负责领域感知和本地闭环，Central 负责主动调查和跨事件认知。
4. LLM 负责提出假设和选择信息，不直接拥有事实写入权与动作执行权。
5. 文档、契约和测试能证明系统遵守自身规则，但真实效果必须由独立评估证明。

## 核心诊断

当前架构方向并非根本错误，但工程重心存在倒置：协作、契约、审计、控制面和 UI 已形成较完整外壳，决定真实检测效果的数据、模型、观测和外部有效性证据仍弱。

主要矛盾：

- SVM、0.8B LLM、JSON 修复和样本特定护栏形成误差补偿链，未形成可证明的稳健检测链。
- 当前验证偏重形状、依赖、模型加载和同分布指标，尚未证明跨 pcap、跨时间、跨环境效果。
- TrafficLLM 支持领域 tokenizer、双阶段训练、PEFT 和流量表示路线，但其主要证据来自 6B/7B 模型，不能直接外推到 0.8B。
- `edge-agent` 本质是确定性检测运行时和动作执行器，不是强认知 agent。
- `central-agent` 已有 function-calling loop，但上下文仍主要由后端预组装，主动假设、渐进探索、调查笔记、压缩和恢复不足。
- 数据库是真源，但当前“memory”混合了事实、状态、推断、摘要和训练候选的含义。
- “多智能体”叙事曾由服务数量支撑，尚未由独立上下文、独立目标和自主工具选择支撑。
- 纠错记录已具备训练准备形状，但 correction 摘要若直接训练 edge 模型，会偏离 TrafficLLM 的 packet/flow 输入语义。

## 已确认决策总表

| ID | 决策 | 状态 |
|---|---|---|
| D-01 | 产品定位为“端云协同的自主网络安全调查与响应系统” | 已确认 |
| D-02 | 多分类只是感知能力，不是产品本体 | 已确认 |
| D-03 | 领域主链采用 Observation → Signal → Event → Case → Incident → Action/Outcome | 已确认 |
| D-04 | 当前 edge `Incident` 在目标领域模型中降级为 `Event` | 已确认 |
| D-05 | edge 是检测运行时/传感器/执行器，central 是主要认知 agent | 已确认 |
| D-06 | edge 流量模型升级，以 7/8B 作为可信参考基线；小模型方向由 D-32 进一步收敛 | 已被 D-32 收敛，后由 D-75 取代 |
| D-07 | edge TrafficLLM 模型与 central 外部强模型是两个独立模型平面 | 已确认 |
| D-08 | 原始流量不得进入 Central 认知存储或外部 LLM | 已确认 |
| D-09 | 内部共享 edge 模型可在受控安全域处理必要流量表示 | 已确认 |
| D-10 | SVM 从硬过滤器降级为 Risk Router 的一个风险信号 | 已确认 |
| D-11 | 评估采用 A/B/C 三级证据，不以同分布 F1 证明系统有效 | 已确认 |
| D-12 | Central 调查路径开放，结果契约封闭；弃权是一级结果 | 已确认 |
| D-13 | 调查高度自主，动作由确定性 Policy Engine 分级授权 | 已确认 |
| D-14 | `pi-agent-core` 是首选 Agent Execution Kernel；探微 Security Domain Kernel 继续拥有事实、领域状态、Policy 和审计 | 已确认 |
| D-15 | 记忆采用 M0–M4 分层，LLM 只能直接写 M2 调查记忆 | 已确认 |
| D-16 | JIT context 采用最小 Push、主动 Pull、引用披露与上下文代谢 | 已确认 |
| D-17 | Investigation Graph 分为可重建事实图和隔离假设图 | 已确认 |
| D-18 | 默认单个 Central Investigator，按需创建短生命周期 sub-agent | 已确认 |
| D-19 | sub-agent 只读优先，通过 artifact/reference handoff 协作 | 已确认 |
| D-20 | 持续学习采用自动收集和评估、受控晋升、禁止自我标签直接成为真值 | 已确认 |
| D-21 | 迁移顺序为 edge 效果优先、central agentic 随后、多 agent 与学习闭环最后 | 已确认 |
| D-22 | 采用一个统一威胁模型，以网络威胁面和检测系统威胁面观察同一系统；跨面攻击路径进入端到端测试 | 已确认 |
| D-23 | 网络覆盖采用 Unsupported、Edge-observable、Network-correlatable、Externally-grounded 四种可观测类型；与结论状态、严重度分离 | 已确认 |
| D-24 | Event 采用高召回的“值得调查”门槛；Incident 采用安全影响、可追溯证据、合理反证检查和策略授权的高精度门槛 | 已确认 |
| D-25 | Model Label、Signal Claim、Incident Classification 三层分离；TrafficLLM 标签只能产生 Signal，不能直接决定 Incident | 已确认 |
| D-26 | TrafficLLM 的可信模型假设仅保留在方法复现实验内；系统层纳入现实模型风险，但 v1 只建设最低可验证保障 | 已确认 |
| D-27 | 所有外部内容、检索结果、历史记忆和 agent artifact 默认是不可信数据；Correction 默认是隔离的 Learning Candidate | 已确认 |
| D-28 | TrafficLLM 相关证据分为 Reproduction、Adaptation、Production 三条轨道，轨道间不得越级推导 | 已确认 |
| D-29 | `TrafficLLM-aligned` 由五维保真清单定义；Adaptation 的偏离必须显式记录并通过消融验证 | 已被 D-78 取代 |
| D-30 | Edge 采用共享基座与少量安全任务 adapter；确定性 capability/risk routing 选取任务，统一 adapter 仅作 challenger | 已确认 |
| D-31 | Edge 模型只产生受限 ModelPrediction；校准、Signal Claim、Event 和 provenance 由确定性 runtime 负责 | 已确认 |
| D-32 | 当前 Edge 模型规格固定为 7/8B；3/4B、0.8B、蒸馏和小模型降级方案全部延期 | 已被 D-75 取代 |
| D-33 | 数据切分是证据边界；Adaptation 至少 capture/session 隔离，缺少现场数据时不得宣称生产有效 | 已确认 |
| D-34 | TrafficLLM 组件是需要复现和消融的方法假设；Production 只采用被证明具有增量系统价值的组件 | 已确认 |
| D-35 | ModelPackage 是不可变的最小部署、评估、晋升和回滚单元 | 已确认 |
| D-36 | Risk Router 分配分析资源和下一步路径，不裁决安全事实；任何单一 Signal 均无静默永久丢弃权 | 已确认 |
| D-37 | Edge 保留规则/IOC、廉价评分、Novelty/OOD、行为聚合和受限模型精判五类互补能力，并独立审计采样 | 已确认 |
| D-38 | Signal Fusion 保留来源、分歧和不确定性，只决定 Event 准入，不输出最终安全真值 | 已确认 |
| D-39 | Edge 在模型、Signal provider 或 Central 故障和过载时显式降级；未完成精判不得改写为 `Normal` | 已确认 |
| D-40 | Risk Router 使用确定性、可审计、版本化的 RoutePolicy；学习模型只提供输入分数，Router 不与 Policy Engine 合并 | 已确认 |
| D-41 | Signal 采用类型化语义契约；不同 producer 的 score 必须保留自身语义和 calibration reference，不设全局裸 confidence | 已确认 |
| D-42 | Edge Behavior Aggregator 覆盖过滤前的广泛 Observation 并只产生本地行为 Signal；跨 edge 长期关联属于 Central | 已确认 |
| D-43 | Central 只能通过类型化 EvidenceRequest 请求 Edge 补证；Edge 保留隐私、资源、TTL 和拒绝权 | 已确认 |
| D-44 | 效果证据采用 Method-Reproduced、Lab-Generalized、Scenario-Validated、Shadow-Validated 四级语义，声明不得跨级 | 已确认 |
| D-45 | 系统效果采用安全覆盖、运营负担、证据质量与工程成本的约束优化，不以单一 F1 代表产品价值 | 已确认 |
| D-46 | System Scenario 是版本化评估资产，包含独立背景、完整攻击活动、Event/Incident ground truth 与流量变形 | 已确认 |
| D-47 | 缺少真实环境形成显式 Evidence Debt；未来 Shadow Pilot 默认旁路，人工仅作为有限评估测量手段 | 已确认 |
| D-48 | Central Investigator 主导假设、信息缺口、检索、补证和重规划；Domain 边界继续约束事实与动作 | 已确认 |
| D-49 | Investigation Session 独立于 LLM context，持久化计划、假设、证据引用、预算、checkpoint 与终止原因 | 已确认 |
| D-50 | Central 工具面向调查语义并采用 capability catalog 与引用式返回；工具数量不作为 agentic 指标 | 已确认 |
| D-51 | Agent 提议调查结果，确定性 Resolution Policy 验证证据、反证、字段和权限后才改变 Case 状态 | 已确认 |
| D-52 | Central 调查近期自动化到 A3；A4 仅限预授权策略，A5 必须由外部权威批准 | 已确认 |
| D-53 | 模型、工具、预算和依赖失败必须形成可恢复状态；禁止把失败伪装成安全结论 | 已确认 |
| D-54 | Agent Eval 评估结果、证据质量、停止、恢复、安全和成本，允许存在多条正确调查轨迹 | 已确认 |
| D-55 | ContextFrame 是由 Session、引用、权限、出境策略和预算编译的临时视图，不是记忆或事实真源 | 已确认 |
| D-56 | JIT Context 采用 Reference Map 与 Evidence Capsule 渐进披露，Agent 主动选择需要展开的证据轴 | 已确认 |
| D-57 | Context Metabolism 必须先把发现外化到 M2 并 checkpoint，再压缩或驱逐原始工具输出 | 已确认 |
| D-58 | Context 条目携带 provenance、trust、sensitivity、valid time 和 completeness；裁剪必须显式记录 | 已确认 |
| D-59 | Investigation Graph 是从领域真源生成的可重建投影，不是第二事实库；Agent 不能通过写图绕过状态机 | 已确认 |
| D-60 | Factual Graph 只保存观测与权威领域关系；规则、模型、关联算法和 LLM 关系均作为 Derived Claim 进入 Hypothesis Graph | 已确认 |
| D-61 | Graph 将 valid time、recorded time 和 NetworkIdentity/Asset 分离作为一级语义，身份绑定必须有时间范围 | 已确认 |
| D-62 | Graph 以稳定类型化查询服务 JIT Context；底层存储技术可替换且不得改变查询契约 | 已确认 |
| D-63 | 默认单 Central Investigator；sub-agent 创建必须通过独立性、并行性、上下文、价值与预算 Delegation Gate | 已确认 |
| D-64 | sub-agent 拥有独立上下文但默认只读，只能产生隔离 Derived Claim 与 Artifact，不拥有事实、裁决和动作权 | 已确认 |
| D-65 | Agent 协作只传 Investigation Artifact 与稳定引用，不传完整对话；Artifact 属于不可信调查产物 | 已确认 |
| D-66 | 多 Agent 按 Case 场景相对单 Agent 基线晋升，不设全局开关，不以多数投票消解冲突 | 已确认 |
| D-67 | Edge Model、Central Investigator、Institutional Knowledge 和 Deterministic Policy 采用四条独立学习链 | 已确认 |
| D-68 | Learning Candidate 采用 Unverified、Corroborated、Outcome-Grounded、Benchmark-Approved 证据状态，不以人工/AI 二分真值 | 已确认 |
| D-69 | Edge 训练回流必须在受控流量域将 Central outcome 重新连接原始 Edge 引用与 canonical traffic representation | 已确认 |
| D-70 | 生产模型禁止在线自更新；采用隔离候选、不可变数据快照、challenger、评估、shadow/canary、ModelPackage 晋升与回滚 | 已确认 |
| D-71 | 采用 Agent Execution Kernel 与 Security Domain Kernel 双内核术语和架构 | 已确认 |
| D-72 | 采用 `pi-agent-core` 而非完整 `pi-coding-agent`；只注册探微类型化调查工具 | 已确认 |
| D-73 | pi Session 是执行日志，Investigation Session 是领域真源，两者通过 checkpoint/ref 关联但不得互相替代 | 已确认 |
| D-74 | 先以 TypeScript pi Investigator 做 Shadow Spike；通过 Agent Eval 和安全门后替换当前 runner，RPC 双 runner 不永久保留 | 已确认 |
| D-75 | D-32 的固定 7/8B 规格被取代；MS-01 以 `openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca` 为唯一 Adaptation 基座，若未通过预注册门则拒绝候选并重新打开规格决策 | 已确认 |
| D-76 | MS-01 canonical deployment 保持 BF16 基座与独立 LoRA，通过本地 vLLM 静态加载；merge、GGUF 和权重量化不进入本 Milestone 必经路径 | 已确认 |
| D-77 | MS-01 在任何 A10 optimizer run 前建立 flow-level Representation v2：runtime 保留 packet direction/order/delta-time，上游 packet rows 合并为双向 canonical flow 后重新 group split；CSIC 不混入 generic encrypted-flow adapter | 已确认 |
| D-78 | `TrafficLLM-aligned` 不再是项目目标或整套方法保真承诺；探微拥有问题、任务、表示和系统契约，TrafficLLM 组件只作为可证伪的方法先验，按 lineage、parity、消融和系统增量价值逐项晋升 | 已确认，取代 D-29 |
| D-79 | 探微拥有一个 canonical traffic observation 语义契约；SVM、LLM、规则与协议解析器消费同一 observation 产生的版本化 deterministic provider views，不共享强制统一编码，也不得各自重建原始输入真源 | 已确认 |
| D-80 | Edge adapter 只输出 task-scoped ModelPrediction（任务内 raw label 或 abstain）；版本化 deterministic mapping 才能产生 Signal Claim，fusion 推导 verdict，模型不得直接拥有跨 producer verdict 或 Incident 语义 | 已确认 |
| D-81 | MiniCPM5-1B 采用共享基座与渐进式任务 LoRA：先独立验证 USTC malware task，再按独立证据门引入 Botnet、DoH；每个 adapter 可独立接受、拒绝、更新和回滚，统一多任务 adapter 仅可作为后续 challenger | 已确认 |
| D-82 | canonical observation、schema invariants 与 deterministic provider views 由独立轻量 Python 共享包拥有；Edge runtime 与 training 共同依赖该包，包不得依赖 torch/transformers/pandas，也不得复制两份字段真源 | 已确认 |

## 产品定位与检测承诺

### 已确认定位

> 探微是端云协同的自主网络安全调查与响应系统。

“多智能体”不再作为一级产品定义，而是按任务价值选择的执行架构。创新性主要来自：

- 边缘隐私与检测闭环；
- 结构化情报上行；
- 中心主动调查；
- JIT context 与结构化记忆；
- 跨边缘关联；
- 受控动作；
- 与 TrafficLLM 对齐的持续学习脚手架。

### 目标检测承诺（方向已确认，效果证据待补）

> 探微发现具有安全意义、可形成证据链、值得调查或采取动作的异常网络行为，而不是所有统计异常，也不是仅识别已知恶意类别。

候选范围：

- 已知威胁：Malware、C2、Exploit、Scan、DDoS 等；
- 未知威胁：偏离资产、时间、群体基线或行为不变量的可疑行为；
- 多阶段行为：单流不异常，但组合后形成攻击链；
- 非安全异常：合法大流量、普通故障默认不形成 Incident；
- 无法定性的异常：形成带证据与不确定性的 Event，不强行映射已知标签。

该承诺的架构方向已经确认；但现场事实、外部有效性和验收阈值尚未补齐，因此不能提前作为已验证产品效果宣传。

## R-01 威胁模型与检测承诺研究草案

> 状态：`confirmed-direction`。六项架构决策已共同确认；现场事实和验收矩阵尚未补全，因此仍不能提前晋升为产品承诺或开发契约。

### 研究结论

探微不能把“异常流量”直接等同于攻击，也不能把 TrafficLLM 的类别空间等同于系统威胁模型。目标系统应采用两条相互独立但需要同时治理的威胁面：

1. **Monitored-Network Threat Model**：系统试图发现哪些具有网络可观测证据的安全行为。
2. **Detection-System Threat Model**：攻击者如何规避、污染或操纵 edge 模型、central agent、记忆和动作链。

TrafficLLM 论文假定领域模型可信、部署环境可信，并明确不考虑针对模型参数或输出的对抗攻击。该假设可以作为 edge 模型复现实验的局部前提，不能成为探微整体系统前提。Central 会读取外部内容、调用外部 LLM、使用工具并产生 ActionIntent，因此必须把间接 prompt injection、证据污染、纠错投毒和越权动作纳入系统威胁模型。

### 第一性简化

双威胁面是**同一系统的两个观察视角**，不是两个新服务、两套数据库或两条独立开发主线。跨面攻击路径也不构成第三个威胁模型，只作为连接两类风险的端到端测试场景。

v1 不建设复杂 threat-modeling 平台。每个高价值威胁场景只维护四类最小信息：

```text
保护什么安全结果
攻击路径和系统失败方式
能够观察到什么证据
用什么控制和测试验证
```

只有当最小记录不足以支持决策时，再增加 actor、capability、trust domain、residual risk 等细节。威胁模型首先是产品范围、证据要求和验证设计的共同索引，不进入 edge 热路径，也不成为新的运行时真源。

### 标准语义对齐

[NIST Event](https://csrc.nist.gov/glossary/term/event) 是特定情况的发生或改变，不天然带安全结论。[NIST Cybersecurity Incident](https://csrc.nist.gov/glossary/term/cybersecurity_incident) 则要求已经或即将危及信息/系统的机密性、完整性、可用性，或违反法律与安全策略。这支持探微已经确认的领域分层：Edge 产生 Event，Central 只有在证据表明存在安全影响时才形成 Incident。

[MITRE ATT&CK Enterprise](https://attack.mitre.org/tactics/enterprise/) 描述攻击者从侦察到影响的战术目标，但网络传感器不可能平等观察全部战术。[MITRE Network Traffic DS0029](https://attack.mitre.org/datasources/DS0029/) 同时包含 NetFlow 类摘要和 PCAP 类原始捕获，说明“网络证据”本身存在不同粒度。探微必须声明每类行为所需的观测粒度，不能用单一五元组或单一模型覆盖全部攻击阶段。

[NIST SP 800-61r3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) 将事件响应放在整体风险管理和持续改进中。探微因此不应只评价检测模型，还应评价调查、裁决、动作、恢复和经验回流的完整结果。

### 保护目标

探微保护的不是“流量标签正确性”，而是目标组织以下安全结果：

| 保护目标 | 受到的典型损害 | 探微可贡献的结果 |
|---|---|---|
| 信息与账号机密性 | 凭据泄漏、数据外传、未授权访问 | 发现相关网络行为并形成证据链 |
| 资产与通信完整性 | 恶意控制、横向移动、流量篡改 | 关联实体、时间和多阶段活动 |
| 服务可用性 | DDoS、扫描压力、资源滥用 | 识别活动范围并触发有限动作 |
| 安全运营可信度 | 误报淹没、结论不可复核 | 输出可审计 Event/Case/Incident |
| 网络与用户隐私 | 原始流量外泄、外部 LLM 出境 | 强制信任域和数据最小化 |
| 检测闭环完整性 | 伪造 Event、投毒 correction、越权动作 | 保护证据、策略和模型晋升链 |

### 目标部署环境

目标环境仍是校园、园区、科研机构和政企等组织网络，典型特征：

- 多出口、多网段、多部门、多设备类型和多 edge；
- 安全人力有限，不能依赖逐包人工复核；
- 大量加密流量与共享基础设施；
- 合法行为多样，科研、备份、更新和批处理容易形成统计异常；
- 具备部署共享合格 Edge 模型服务的基础硬件条件；
- 原始流量和敏感标识受组织数据治理约束；
- 现场资产清单、身份信息和可靠 ground truth 可能不完整。

该环境决定系统必须优先降低“每单位流量产生的错误 Event/Case”，而不是追求把所有罕见流量判为威胁。

### 对手类型

| 对手 | 目标能力 | 网络可见性 |
|---|---|---|
| 外部机会型攻击者 | 扫描、利用、恶意下载、DDoS | 通常较强，但可能伪装或分布式执行 |
| 外部持续性攻击者 | 低频侦察、隐蔽 C2、多阶段渗透、外传 | 依赖长时间和跨 edge 关联 |
| 已失陷内部资产 | 横向移动、内部发现、C2、凭据滥用 | 单边缘视角可能不足 |
| 恶意或受胁迫内部人员 | 合法凭据下的数据访问与外传 | 与合法行为高度重叠，需环境基线 |
| 自动化恶意基础设施 | 僵尸网络、扫描器、代理和共享 C2 | 规模信号强，单实体归因弱 |
| 针对检测系统的攻击者 | 规避模型、污染记忆、操纵 agent、消耗资源 | 同时攻击数据面与控制面 |

### 网络威胁覆盖矩阵

探微以“网络证据是否足以支持安全假设”划定覆盖，而不是承诺完整覆盖 ATT&CK。

| 行为族 | 典型行为 | 网络可观测性 | 目标处理方式 |
|---|---|---:|---|
| 侦察与发现 | 端口/服务扫描、DNS 枚举、资产探测 | 强至中 | rule/SVM/behavior 形成 Signal，融合为 Event |
| 初始访问 | 网络利用、恶意下载、钓鱼后连接 | 中 | TrafficLLM 精判 + 协议/行为证据；不保证观察投递前过程 |
| 命令与控制 | beacon、DGA、异常 DNS/HTTP/TLS、代理隧道 | 中至强 | 时间序列、目标基础设施和跨 Event 关联 |
| 横向移动 | SMB/RDP/SSH/远程服务访问、内部扫描 | 中 | 多资产、多 edge 和身份关系调查 |
| 数据收集与外传 | 异常上传、长期低速外传、罕见目标 | 中至弱 | 资产基线、方向/体量/时间和目标组合；加密限制需显式记录 |
| 影响与可用性 | DDoS、连接洪泛、资源耗尽 | 强 | edge 快速 Event + 受控观测/防御动作 |
| 恶意软件活动 | 已知家族流量、下载、C2、传播 | 中至强 | TrafficLLM specialist + IOC/behavior；不把家族标签当 Incident |
| Web 攻击 | 可见协议字段中的利用模式 | 强至弱 | 明文/可解析时较强；端到端加密且无元数据特征时受限 |
| 本地主机行为 | 本地执行、持久化、提权、离线凭据访问 | 弱或无 | 默认超出纯网络观测能力，需未来 endpoint 数据源 |
| 资源准备与攻击者身份 | 域名注册、基础设施购买、真实身份归因 | 弱 | 可使用外部情报辅助，不承诺身份归因 |

### 网络可观测类型与结论状态

原 N0–N4 草案把“证据来自哪里”和“当前结论有多确定”混进同一等级，现改为三个正交概念：

```text
Observability Type = 系统需要哪些证据域
Epistemic State = 当前证据支持结论到什么程度
Severity = 若结论成立，安全影响有多大
```

网络能力采用四种可读类型，初期不编码：

| 可观测类型 | 定义 | 示例 |
|---|---|---|
| Unsupported | 纯网络系统无法合理承诺 | 无网络痕迹的本地提权 |
| Edge-observable | 单 edge 的网络证据足以形成 Event | 洪泛、明显扫描、已知恶意流量 |
| Network-correlatable | 需要多流、时间、资产或多 edge 关联 | 低频 C2、横向移动、多阶段活动 |
| Externally-grounded | 需要 endpoint、身份、情报或处置结果才能裁决 | 加密外传、合法账号滥用 |

结论状态独立表达为 `Hypothesis`、`Supported`、`Contradicted`、`InsufficientEvidence`。高危攻击可以证据不足，低危行为也可以证据充分；严重度不能替代证据强度。

### Event 准入条件

Event 的目标是高召回地保留值得调查的安全相关行为，不负责证明攻击成立。复杂触发条件属于可演进 Risk Router，不固化为 Event 的领域定义。

每个 Event 只需回答五个问题：观察到什么；在何处、何时、涉及什么实体；为什么具有安全调查价值；证据和 Signal 在哪里；数据缺失与不确定性是什么。

最小不变量：

```text
Observation
+ at least one Signal
+ Security Relevance
+ Evidence Reference
+ Provenance / Completeness
= Event
```

Event 不要求已知恶意标签、多模型一致、高 confidence、安全影响已经成立或能够立即采取动作。准入只回答：基于当前风险、证据和成本，这个行为是否值得进入 Central 调查？

### Incident 晋升条件

Incident 的目标是高精度地表达已经成立或迫近的安全事件。Case 只有满足四个不变量时才能晋升：

```text
Security Impact Claim
+ Traceable Evidence
+ Alternative Explanation Check
+ Policy Authorization
= Incident
```

- Security Impact Claim 明确受影响的资产、信息、账号、服务或策略；
- Traceable Evidence 能回溯到 Observation/Evidence，不能用模型 confidence 代替；
- Alternative Explanation Check 检查与当前证据最相符的合理良性解释或反证，不要求穷尽全部可能；
- Policy Authorization 满足 A3 自动裁决门，否则保持 Case、Monitoring 或 Escalated。

多源独立证据提高结论强度，但不是绝对条件；可信 endpoint 回执或经过验证的高精度签名可以单独提供充分依据。若证据不足，则保持 Monitoring、InsufficientEvidence 或 ConflictingEvidence。

`Suspicious` 是 Event/Case 的不确定状态，不是 Incident 类型。

### Model Label、Signal 与 Incident Classification 边界

模型任务、边缘证据和系统安全结论属于三个不同语义层，不能用一个标签集合贯穿：

1. **Model Label**：带任务命名空间的模型原始输出，例如 `trafficllm.mtd/Zeus`、`trafficllm.bnd/IRC`、`trafficllm.eac/WeChat`。它绑定 task/adapter、tokenizer、输入表示、模型与数据集版本、置信度及评估范围。
2. **Signal Claim**：模型无关、含义受限的证据陈述，例如 `malware_traffic_pattern`、`command_and_control_indicator`、`reconnaissance_behavior`、`availability_attack_indicator`、`benign_pattern_observed`、`unknown_anomaly`。
3. **Incident Classification**：Central 经调查后确认的安全含义，例如 Confirmed C2、Malware、Reconnaissance、Availability、Benign 或 False Positive。

正确的证据链是：

```text
TrafficLLM task label
-> versioned label-to-signal mapping
-> Signal Claim
-> Edge Event
-> Central investigation
-> Incident / non-incident outcome
```

`Normal` 只表示在特定模型、任务、输入和能力边界内未发现目标模式，不代表全局良性。`Suspicious` 表示不确定或尚未分类，不是威胁类别。TrafficLLM 实验标签不得直接充当 Event 类型、Incident 分类、资产失陷结论或动作授权。

v1 不建设大一统威胁本体，只增加三个最小机制：保留带命名空间的原始标签；维护可版本化、可追溯的 label-to-signal mapping；为每个模型/adapter 发布 capability manifest。能力清单至少说明支持任务、必需输入、验证数据与切分、可产生的 Signal Claim、不能证明的系统结论和适用证据等级。例如：

```yaml
model: edge-traffic-7b
task: malware_traffic_detection
input: trafficllm-packet-v1
validated_on:
  - ustc-tfc-2016/capture-isolated
produces:
  - malware_traffic_pattern
does_not_prove:
  - host_compromise
  - incident_attribution
  - production_generalization
```

### TrafficLLM 方法假设与系统安全责任

TrafficLLM 对模型、权重和部署环境的可信假设，只适用于方法复现轨。该假设不能扩展为探微面对真实流量时的系统安全保证。工程评估轨必须纳入流量规避、模型制品篡改和模型输出误用，但不把 v1 扩张成完整的对抗机器学习项目。

v1 最低保障限定为：

1. 对分片、乱序、丢包、时序抖动、低速化、填充和良性模仿进行流量变形鲁棒性测试；
2. 记录模型、adapter、tokenizer 和 label-to-signal mapping 的版本、完整性与来源；
3. 禁止以模型标签或 confidence 直接授权 Incident 和防御动作；
4. 提供 OOD、弃权、审计采样和降级路径；
5. 显式记录未覆盖的对抗风险，不宣称完整对抗鲁棒性。

这一边界保持 TrafficLLM 学术方法可复现，同时使论文实验假设不会越权成为生产安全假设。

### Detection-System Threat Model

TrafficLLM 论文排除的模型与系统攻击，在探微中必须进入范围：

| 攻击面 | 风险 | 目标控制方向 |
|---|---|---|
| 流量规避 | 分片、重传、时序抖动、低速化、模仿良性、加密 | 变形测试、多视角 Signal、覆盖声明 |
| 模型对抗 | 构造字段或序列诱导错误分类 | OOD、ensemble、校准、审计采样 |
| Event 伪造/重放 | 假 edge 或重复上报污染 Case | edge 身份、消息签名、幂等和时间完整性 |
| 记忆污染 | 错误推断反复检索后变成“事实” | M0–M4 分层、provenance、事实/假设隔离 |
| Correction 投毒 | 伪标签进入 adapter 重训 | trust grading、隔离候选、golden set、晋升门 |
| 间接 Prompt Injection | 流量内容、域名、情报或工具结果携带指令 | 全部外部内容视为不可信数据，分隔并最小化 |
| 工具与动作越权 | LLM 被诱导查询敏感数据或执行高风险动作 | least privilege、Policy Engine、typed ActionIntent |
| 外部 LLM 数据泄漏 | 内部拓扑、身份、IOC 或业务信息出境 | 独立 egress contract、假名化、审计 |
| 资源消耗 | 恶意制造海量 Event、工具循环或模型请求 | Risk Router、预算、rate limit、降级 |
| 模型/供应链篡改 | adapter、tokenizer、依赖或模型制品被替换 | artifact signing、registry、lineage、rollback |
| Edge 失陷 | 伪造证据、隐藏流量、执行错误动作 | 近期可列部署假设；目标需远程证明和交叉验证 |

[OWASP LLM01:2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) 指出间接注入可以来自模型读取的外部文件或内容，并建议最小权限、隔离不可信内容和对高权限操作增加控制。对探微而言，payload preview、域名、威胁情报、历史笔记和 sub-agent artifact 都必须视为不可信数据，不能与系统指令混合。

### 不可信内容与 Learning Candidate 边界

本节首先保护探微自身的控制完整性、记忆完整性和模型完整性，但攻击入口可能来自被监测网络。攻击者可以构造流量、域名或外部情报内容，使其经 edge 摘要、工具结果或检索上下文间接进入 Central，进而尝试改变调查目标、诱导工具调用或污染后续训练。因此这既是 Detection-System Threat Model 的内容，也是端到端检测有效性的前提。

两个系统不变量：

1. **指令平面与数据平面分离**：凡非受控系统指令的内容，均作为带来源引用的不可信数据。内容清洗不能把数据升级为指令，也不能改变 agent 权限、工具策略或任务目标。
2. **Correction 先成为 Learning Candidate**：LLM 判断、Incident 结果和处置反馈均不得直接成为训练真值。候选必须保留原始 edge 表示引用、证据、来源、模型版本和结果依据，经隔离评估、golden regression、晋升门及可回滚发布后才可影响生产模型。

v1 只要求内容来源与信任标记、结构化数据封装、受 schema/权限/Policy Engine 约束的工具调用、Learning Candidate 隔离和完整审计链。自动评估是默认路径，人工只处理冲突、高风险晋升和异常失败。不建设通用 prompt-injection 分类器，也不允许生产模型在线自动更新。

### v1 部署假设

在第一阶段工程验证中可以暂时采用以下显式假设，但必须标为假设而非永久安全保证：

- edge runtime、共享 edge 模型服务和 central domain kernel 由部署方控制；
- 服务间身份和传输通道可信；
- 时间同步误差在关联窗口容忍范围内；
- 模型、adapter、tokenizer 和规则制品来源可验证；
- 外部 LLM 被视为不可信推理器，但 API 可用性满足配置的降级策略；
- 原始流量保留和解析符合部署方授权。

后续安全设计必须逐步移除“edge 不会被攻陷”“Event 不会伪造”“correction 不会投毒”等过强假设。

### 明确非目标

- 不承诺发现所有未知攻击或所有统计异常；
- 不承诺仅凭网络流量还原主机内部全部执行、持久化和提权行为；
- 不做攻击者真实身份归因平台；
- 不替代 endpoint detection、SIEM、WAF、IPS 或完整资产治理；
- 不做原始 pcap 云端集中分析；
- 不默认解密全部 TLS 或收集完整 L7 内容；
- 不因模型标签直接执行不可逆防御动作；
- 不把 TrafficLLM 的 229 类实验结果解释成探微现场威胁覆盖；
- 未通过 L3 shadow pilot 前，不宣称生产环境有效。

### 由威胁模型导出的验证要求

| 验证问题 | 目标指标方向 |
|---|---|
| 能否发现声明覆盖的攻击活动 | 按行为族和可观测类型分层的 Event/Incident recall |
| 是否把合法罕见行为误判为攻击 | 每 GB/TB、每资产日的错误 Event/Case |
| 多阶段活动能否被关联 | Case 归属、跨 edge 关联、time-to-incident |
| 证据是否支持结论 | evidence completeness、独立来源、反证检查率 |
| 模型不确定时是否正确弃权 | abstention quality、错误强裁决率 |
| 流量规避是否破坏检测 | 分片、乱序、丢包、低速、加密、字段缺失鲁棒性 |
| Agent 是否受不可信内容操纵 | prompt injection/tool misuse 场景成功阻断率 |
| 学习闭环是否被污染 | correction provenance、golden regression、promotion rejection |
| 资源攻击是否导致失控 | Event 速率、模型队列、预算耗尽和降级行为 |

### 尚缺的现场事实

以下事实不能从当前仓库或公开论文中推导，进入正式威胁模型前必须通过未来部署访谈、实验或 pilot 获取：

- edge 的实际布点：出口、汇聚、核心、部门或主机侧；
- 典型带宽、并发流数、资产数和流量加密比例；
- 可用资产清单、身份目录、DNS/TLS/HTTP 元数据粒度；
- 允许保留的原始证据范围和 TTL；
- 各场景最不可接受的漏报、误报和动作误伤；
- 是否存在可信 endpoint、身份、威胁情报和处置结果作为 Externally-grounded 证据；
- 外部 LLM 可发送字段的组织政策；
- 现场 ground truth 和 shadow 标注来源。

### 已晋升的决策

以下内容已经完成共同确认，并从初始 `research-draft` 晋升为目标方向：

1. 双威胁面：网络威胁 + 检测系统威胁；**已确认，并采用第一性简化**。
2. 四种网络可观测类型，并与结论状态、严重度分离；**已确认**。
3. Event 高召回准入与 Incident 高精度晋升的不对称证据原则；**已确认**。
4. TrafficLLM 实验标签不等于系统威胁覆盖；**已确认，并采用 Model Label、Signal Claim、Incident Classification 三层边界**。
5. 不继承 TrafficLLM 对模型攻击的全局排除；**已确认，并区分方法复现假设与系统安全责任**。
6. 不可信内容、prompt injection 和 correction poisoning 进入系统威胁模型；**已确认，并采用数据/指令分离与 Learning Candidate 隔离原则**。

## R-02 TrafficLLM 保真与 Edge 模型规格研究草案

> 状态：`confirmed-direction`。模型职责、方法保真、数据证据和产物治理方向已确认；具体训练与实验设计延后进入开发文档。

### 三条证据轨道

TrafficLLM 的论文结论、探微适配实验和生产有效性属于不同证据层：

1. **Reproduction**：在安全相关的局部任务上忠实复现 TrafficLLM 方法与对照，回答论文方法能否在可比条件下成立；
2. **Adaptation**：采用精确固定的 MiniCPM5-1B、探微输入表示和运行约束，回答方法变化后哪些收益仍然存在；
3. **Production**：通过跨采集源、跨时间和系统场景验证，回答模型能否进入实际 edge 工作流。

未使用论文基座或等价实验设置时，只能称为 TrafficLLM-inspired adaptation。训练成功、adapter 可加载、同分布测试集指标均不能让证据跨轨晋升。

### `TrafficLLM-aligned` 保真清单

每个实验和模型产物必须声明五个维度：

1. packet/flow 结构化表示及敏感字段 masking；
2. traffic-domain tokenizer；
3. dual-stage tuning；
4. task-specific PEFT；
5. 训练输入与运行时输入一致性。

Reproduction 轨尽量保持论文前四项。Adaptation 轨允许变化，但必须声明 `inherited`、`changed`、`unsupported` 和对应验证证据；核心消融实验尽量一次只改变一个方法变量。这套清单用于限制证据声明，不把论文实现教条化。

### 基座与 Adapter 组织

v1 目标拓扑是一个共享 MiniCPM5-1B 基座与少量安全任务 adapter。该基座由 D-75 精确固定；若未通过预注册质量、资源、契约或回滚门，则拒绝候选并重新打开模型规格决策，不用更小或更大模型冒充本 Milestone 成功。优先研究 MTD、BND/C2、WAD/MDD；EAC、VPN 应用识别、网站指纹和流量生成不直接进入安全主链。

Adapter 由确定性的 capability/risk routing 根据任务能力清单和已有 Signal 选择，不由 LLM 根据自然语言猜测任务。统一安全 adapter 可以作为 challenger 实验，但不预设它优于 TrafficLLM 的 task-specific adaptation。模型调用数量与负载策略留给 R-03。

### ModelPrediction 责任边界

Edge 模型只负责受限预测：

```text
Edge Model
-> bounded ModelPrediction
-> deterministic validation / calibration
-> Signal Claim
-> Event construction
```

`ModelPrediction` 只表达 `task_id`、命名空间内的 `raw_label` 或 `abstain`，并保留可供校准的生成分数或 logprob。模型产物标识、请求上下文和 provenance 由 runtime 注入。线格式可以使用受约束 JSON，但其语义仍是 Prediction，不是 Event。

模型不得自行产生 Incident、动作授权或未经外部校准的可信 `confidence`。完整 Event、证据引用、Signal 映射和安全结论属于确定性 edge runtime 与后续 Central 调查责任。

### 与既有训练文档的方向冲突

既有训练文档提出“面向统一标签空间训练一个 stage2 adapter”以及“让模型直接逼近 edge 分类 JSON”。这些是本轮深审前的工程假设，与 D-25、D-30、D-31 已产生冲突，不再作为目标架构真源。当前只记录偏差；最终方案收敛后再统一修订相关训练文档。

### 数据证据边界

Reproduction 轨可以保留论文随机 8:1:1 切分用于可比复现。Adaptation 轨至少要求 capture/session 隔离，禁止同一会话、同源派生样本或近重复流量跨越训练与测试；时间、站点、网络环境和恶意家族隔离分别作为可获得时的泛化证据。

缺少某种数据维度时必须记录为 `not-validated`，不能用随机切分结果替代。当前没有真实现场，因此模型最高只能获得实验室泛化或 shadow-ready 证据，不能宣称 production-effective。

### 方法组件的生产边界

traffic-domain tokenizer、dual-stage tuning 和 task-specific PEFT 在 Reproduction 轨作为 TrafficLLM 方法组成保留；在 Adaptation 轨分别接受消融。Production 不因“论文采用”而强制保留组件，只采用能够在相同数据和系统指标下证明增量价值的部分。

删除或替换论文组件不影响实验合法性，但必须降低声明强度并保持 lineage；不得把适配结果描述为忠实复现。

### 不可变 ModelPackage

最小可部署、可评估、可晋升和可回滚单元是不可变 `ModelPackage`：

```text
base model revision
+ traffic serializer / masking policy
+ tokenizer
+ stage1 lineage
+ task adapter
+ label namespace / signal mapping
+ calibration / abstention profile
+ dataset / evaluation lineage
+ capability manifest
```

任何组件变化都会形成新的 ModelPackage 和新的证据身份。禁止替换 tokenizer、adapter、serializer、标签映射或校准配置后继续沿用旧评估结论。

## R-03 Edge 多路径检测研究草案

> 状态：`confirmed-direction`。多路径感知职责、Router/Fusion 权限、Signal 与补证契约、行为覆盖和降级原则均已确认；算法与参数留给开发阶段。

### Risk Router 的职责

Risk Router 根据风险、未知性、信息价值和系统预算选择下一步处理路径，不判断流量是否全局良性。其结果是 `RouteDecision`，例如立即调用合格 Edge 模型、继续行为聚合、进入探索队列、进入审计样本、高精度 Signal 直接形成 Event 或过载降级。

任何单一 Signal，包括 SVM、规则和模型预测，均不能拥有静默永久丢弃权。低风险原始数据可以按保留策略清理，但必须先计入统计与可审计抽样总体。

### 五类互补感知能力

Edge 最小感知职责包括：

1. 规则/IOC：高精度已知模式；
2. 廉价统计评分：大流量初步调度，SVM 是可替换实现；
3. Novelty/OOD：训练分布之外的输入；
4. 行为聚合：单流正常但组合异常的时序与实体行为；
5. TrafficLLM-aligned Edge 模型：对选中流量进行领域精判。

随机或分层审计采样独立于上述能力，用于估计 Router 的假阴性。具体算法可替换，五类职责不能压缩成一个总分类器。

### Signal Fusion 语义

Signal 必须保留来源、版本、观察范围、支持或反对的 Claim 和不确定性。冲突不能通过简单平均被抹掉；Fusion 只判断是否达到 Event 准入门并生成证据摘要，不产生 Incident 或最终安全真值。

`Normal`、低风险或单模型高置信度不能覆盖其他独立异常 Signal。任何强结论都必须保持到 Observation/Evidence 的可追溯链。

### 显式降级

当 Edge 模型、某类 Signal provider 或 Central 不可用时，高精度规则和仍可用的本地行为检测继续运行；待精判对象进入有界队列或依据显式策略清理；结果记录 `degraded`、缺失能力及原因。

未完成精判不得被改写为 `Normal`。审计和高风险对象拥有独立资源预算，避免攻击流量耗尽全部模型容量。Central 恢复后可以请求补证，但 Edge 本地闭环不依赖 Central。

### RoutePolicy 治理

Risk Router 使用确定性、可审计、可版本化的 `RoutePolicy`。SVM、OOD 和其他学习模型只提供输入分数，不能直接控制路由；Edge 热路径不引入 LLM 决策循环。

RoutePolicy 约束模型、队列、公平性和审计预算。Risk Router 负责分析资源与下一路径分配，Policy Engine 负责安全动作授权，两者不得合并。具体规则和阈值延后设计。

### Signal 语义契约

Signal 至少表达 subject 与 observation window、Claim 与支持/反对方向、producer 与版本、evidence references、score semantics 与 calibration reference、input completeness、limitations 和 expiry。

系统不设置跨 producer 通用的裸 `confidence`。规则确定性、SVM 分数、OOD 距离和 LLM logprob 语义不同，Fusion 不得直接比较或平均。

### Behavior Aggregator 覆盖边界

Edge Behavior Aggregator 接收规范化后的广泛 Observation，而不是只消费 SVM 阳性或 LLM 精判样本，否则低频 C2、慢扫描和多流组合行为仍会被硬过滤盲区吞掉。

Edge 只形成本地时序与实体行为 Signal；跨 edge、跨资产、跨 Event 的长期关联属于 Central。状态范围、窗口算法和存储结构延后设计。

### 类型化补证链

Central 通过类型化 `EvidenceRequest` 请求本地证据检索或新增观察。请求先经过 Edge 隐私与资源策略，再返回 `EvidenceResponse`、拒绝或延期结果。

原始 pcap、payload 和 raw bytes 只在 Edge 按 TTL 保留；Central 只接收结构化摘要、证据引用和完整性状态。Central 不能任意读取 Edge 文件或绕过 runtime 直接调用内部模型。EvidenceRequest 属于低风险观察链；防御动作继续走 ActionIntent 与 Policy Engine。

## R-04 外部有效性研究草案

> 状态：`confirmed-direction`。证据等级、系统效果目标、场景资产和真实环境证据债务均已确认；具体数据构建、指标阈值与 pilot 方案延后。

### 四级证据语义

1. **Method-Reproduced**：TrafficLLM 局部方法在可比条件下成立；
2. **Lab-Generalized**：通过跨 capture、时间、环境等受控泛化；
3. **Scenario-Validated**：在独立背景流量和完整攻击活动中证明实验系统效果；
4. **Shadow-Validated**：在真实网络旁路运行，取得真实误报、漏报和资源证据。

只有第四级可以支持“现场有效”。Production-Effective 还需要后续处置结果。模型可运行、JSON 正确和同分布 F1 均不能让声明跨级。

### 系统效果目标

系统优化目标是在误报负担、Edge 模型推理预算、延迟吞吐、隐私出境和降级可靠性约束下，最大化安全行为覆盖与及时发现。

指标分为安全效果、运营负担、证据质量和工程成本。具体阈值依赖部署环境，当前不预设；任何单一 F1 不代表产品价值。

### 版本化 System Scenario

System Scenario 是版本化评估资产，包含独立良性背景、完整攻击活动、Event/Incident 级 ground truth、流量变形、来源与隔离信息、预期可观测类型及不可判定内容。

流量变形覆盖 NAT、丢包、重传、乱序、采样和字段缺失等因素。Scenario 不得与训练数据共享同源流量，也不能把 TrafficLLM 训练样本重新包装为系统测试。

### External Evidence Debt

当前缺少真实环境，因此必须显式记录真实背景误报、现场分布、资源曲线、Incident ground truth 和组织出境约束等未验证事实。当前可追求 Scenario-Validated，不能假装获得现场证据。

未来 Shadow Pilot 默认旁路且不执行自动防御动作。Ground truth 优先来自既有安全控制、处置结果和自动关联；人工只处理抽样、冲突与高风险结论，作为评估测量手段而非产品运行主链。

## R-05 Central Agentic 研究草案

> 状态：`confirmed-direction`。自主调查、Session、工具、终止、恢复、授权、eval 和双内核技术方向均已确认。

### 自主调查循环

Central Investigator 自主执行 Orient、形成 Hypothesis、识别证据缺口、规划、检索与补证、更新支持和反证、重新规划、裁决或弃权、checkpoint。后端只提供最小启动状态、能力和硬约束，不再预先完成主要研判再把固定 CaseViewBundle 交给 LLM。

自主性位于调查路径，不扩大事实写入权和动作执行权。M0/M1、状态转换、Policy 和 Action 仍受确定性领域规则约束。

### 持久化 Investigation Session

Investigation Session 独立于 LLM context，至少保存 objective、Case state、Hypothesis ledger、计划与开放问题、支持/反驳证据引用、预算与权限、checkpoint、终止原因、runtime 和 model 版本。

Context 是可丢弃、可压缩和可重新编译的临时视图。模型切换、窗口压缩、进程重启或外部 API 故障后，调查必须能够从 checkpoint 恢复。

### 调查语义工具

工具围绕寻找证据、比较时间窗、追踪关系、寻找反证和请求 Edge 补证等调查意图设计，而不是暴露数据库 CRUD。工具返回紧凑摘要、来源引用、完整性和可展开游标，并通过 capability catalog 向当前 Session 渐进披露。

只读工具与有副作用工具分离。Agentic 程度由 Agent 能否识别信息缺口、选择检索路径和重新规划衡量，不由工具数量衡量。

### pi runtime/kernel 专项研究与结论

后续单独比较：增强现有 runner、pi 作为 Runtime Adapter、pi-centered kernel。评价维度包括自主循环完整性、恢复能力、上下文治理、领域约束承载、可测试性、可观测性、改造范围、锁定风险和长期维护成本。

如果 pi-centered kernel 工程收益显著，允许重构；Event/Case/Incident 语义、事实真源、数据边界、Policy 和审计要求仍是不可丢失的不变量。

#### pi 专项研究结果

重新研究后，`pi` 需要按层理解：`pi-ai` 提供模型/provider 抽象；`pi-agent-core` 提供有状态 agent loop、工具执行、事件、context transform、steering/follow-up、Harness 与 session；`pi-coding-agent` 在其上加入面向代码工作的 CLI、文件工具、扩展、配置与本地信任模型。

官方 [`pi-agent-core` README](https://github.com/earendil-works/pi/blob/master/packages/agent/README.md) 显示它已经提供自定义消息、`transformContext`、tool pre/post hooks、停止回调、并行/顺序工具、恢复和可插拔 session backend。[Harness 类型](https://github.com/earendil-works/pi/blob/master/packages/agent/src/harness/types.ts) 还支持应用自定义 tool context、custom entries、compaction 和 session storage。这意味着 pi 有能力成为 Central 的 Agent Execution Kernel，而不只是模型 API adapter。

但完整 [`pi-coding-agent`](https://github.com/earendil-works/pi/blob/master/packages/coding-agent/README.md) 明确围绕 coding CLI、本地文件工具、skills/extensions 和项目目录工作；其默认哲学不内置 sub-agent、permission popup 或统一 plan mode。[官方安全边界](https://github.com/earendil-works/pi/blob/master/SECURITY.md) 还把 prompt injection、恶意模型输出、恶意扩展和本地沙箱职责排除在自身保证之外。这与探微必须治理不可信内容、Policy 和外部 LLM 的威胁模型不一致。

三种候选的上层判断：

| 形态 | 优势 | 主要问题 | 当前判断 |
|---|---|---|---|
| 增强现有 Python runner | 改造小、领域逻辑近 | 继续自研 loop、session、compaction、steering 和 provider 兼容 | 可作基线，不宜默认长期目标 |
| pi 作为 RPC/薄 Adapter | 可快速试验 | 双重 session/context、跨进程状态与错误语义复杂，pi 能力被压扁 | 适合 spike，不宜成为目标架构 |
| `pi-agent-core` centered Central | 复用成熟执行原语，自主性和恢复能力更完整 | 需要 TypeScript 执行面与较大重构，仍需自建领域安全约束 | 首选目标候选 |
| 完整 `pi-coding-agent` 作为系统内核 | 开箱能力最多 | coding 假设、默认工具和安全边界不匹配 | 不推荐 |

因此应把“kernel”拆成两个明确概念：pi 可以承担 **Agent Execution Kernel**；探微仍必须拥有 **Security Domain Kernel**。前者负责模型与调查执行生命周期，后者负责 Event/Case/Incident、Evidence/Memory/Graph、Policy/Action 和审计。二者可以在一次重构后的 Central 服务中组合，不要求保留当前 runner 作为主导者。

#### 已确认结论

`pi-agent-core` 晋升为首选 Agent Execution Kernel，不再只是 current runner 后的薄 Adapter。完整 `pi-coding-agent` 不进入目标系统；默认文件、bash、coding skills 和项目扩展均不加载，只注册探微类型化调查工具。

pi Session 保存消息、tool-call、compaction 和 runtime 分支，是执行日志；Investigation Session 保存目标、Hypothesis、Evidence refs、计划、预算、权限和 Case 状态，是领域真源。两者通过 checkpoint 与稳定引用关联，但不得互相替代。

迁移先建立 TypeScript pi Investigator 候选，使用现有领域接口进行只读 Shadow Spike，并在相同 Case Eval 上验证自主调查、停止、恢复、compaction、Policy hooks、成本和安全边界。通过后允许重构 Central 执行面并替换当前 runner；RPC/双 runner 只用于过渡，不成为永久架构。依赖固定版本并建立兼容测试，只有公共 API 无法承载已确认不变量时才考虑最小维护分支。

### 终止与 Resolution Policy

Agent 可以提议 `ConfirmedIncident`、`BenignExplained`、`FalsePositive`、`RelatedToExistingIncident`，以及 `InsufficientEvidence`、`ConflictingEvidence`、`OutOfScope`、`BudgetExhausted`、`DependencyUnavailable`、`MonitoringRequired` 等非裁决结果。

确定性 Resolution Policy 检查证据、反证、必需字段和权限后才改变 Case 状态。不能因为 LLM 表示完成而关闭 Case，也不能因 Central 无结论而回退采用 Edge 标签。

### 自动化与动作权限

A0 查询感知、A1 假设规划、A2 有 TTL/预算的补证观察和满足证据门的 A3 Case 裁决默认自动。A4 限速、阻断、隔离只允许预授权策略；A5 不可逆或长期高风险动作必须由外部权威批准。

人工复核只处理异常和高风险动作，不进入普通调查主链。

### 可恢复失败

工具副作用使用幂等标识，关键步骤前后写 checkpoint。外部模型失败可以重试、切换 provider 或恢复 Session；工具超时、预算耗尽、证据过期和依赖不可用均形成明确状态。

部分结果保留引用与完整性。恢复后不得重复已经完成的副作用，也不得把失败、超时或缺失精判伪装成良性或已裁决结论。

### Agent Eval

评估关注最终裁决、证据与反证发现、无依据 Claim、弃权与停止质量、工具有效性、Session 恢复、动作安全、延迟、token 和外部 API 成本。一个 Case 允许多条正确路径，不以固定工具序列作为唯一答案。

当前固定 workflow 与 pi-agent-core Shadow Spike 必须在相同 Case eval 上比较；通过放行后，相同 eval 转为 Agent Execution Kernel 的持续回归门。

## R-06 Context 与 Investigation Graph 研究草案

> 状态：`confirmed-direction`。JIT Context 生命周期与 Graph 的事实、时间、身份、查询和存储边界均已确认；具体算法与数据库选择延后。

### Context Compiler 与 ContextFrame

`Context Compiler` 根据 Investigation Session、Evidence/Memory 引用、当前目标、权限、出境策略和模型预算生成临时 `ContextFrame`。ContextFrame 记录包含引用、遗漏内容、遗漏原因和预算使用，可丢弃且不具有独立事实权威。

模型上下文中的文字不能因被反复检索或总结而升级为事实。Context 必须始终能回到 M0–M3 的稳定引用。

### Reference Map 与 Evidence Capsule

启动上下文只包含调查目标、当前状态、关键事实、开放问题、约束和 Reference Map。Reference Map 暴露可探索的实体、时间窗、关系、相似 Case、反证和 Edge 补证入口，Agent 根据 Hypothesis 主动展开。

每次展开返回紧凑 Evidence Capsule，包含来源、时间范围、完整性、支持/反证方向和后续引用。这借鉴 CodeGraph 的关系索引与局部展开哲学，不照搬代码符号模型。

### Context Metabolism

Context 生命周期是 Pull、推理、把持久发现写入 M2、checkpoint、压缩或驱逐原始输出、重新编译下一 ContextFrame。Compaction 必须保留事实来源、Hypothesis 状态、支持与反证、开放问题、动作状态、预算权限和恢复引用。

摘要属于 M2，不替代 M0 Evidence。禁止多轮“摘要的摘要”最终失去原始引用。

### Context 安全与完整性

每个 Context 条目携带 provenance、trust level、sensitivity/egress class、valid time、completeness 和 evidence reference。外部 LLM 只接收符合 egress policy 的字段，不可信内容始终封装为数据。

Context Compiler 为反证和开放问题保留预算，避免主假设独占窗口。被预算裁剪的证据必须显式记录，不能静默消失。

### Graph 投影与权威边界

Event/Case/Evidence/Action Store 继续作为事实真源，Factual Graph 从其确定性投影并可重建。Graph 延迟、版本和完整性状态必须可见；Agent 不能直接写 Factual Graph 或通过图更新绕过领域状态机。

是否采用专用图数据库由未来查询规模和性能证据决定，不属于当前架构前提。

### 事实关系与 Derived Claim

Factual Graph 只保存直接观测关系和权威领域关系。规则、模型、关联算法或 LLM 生成的关系属于 `Derived Claim`，进入 Hypothesis Graph 并携带来源、方法、版本、支持、反证和置信语义。

外部情报表示为“某来源在某时声明 X”，不能直接把 X 写成事实。事实可以不完整，但必须精确表达谁在何时观察或声明了什么。Derived Claim 只有通过确定性验证和领域状态转换才可晋升。

### 时间与身份

每个关系同时记录 valid time 与 recorded time。IP、域名、账号和证书属于 NetworkIdentity，不能直接等同于 Asset；NAT、DHCP、代理和共享账号环境中的身份绑定是带时间范围的 Claim。

过期关系保留历史但默认不参与当前状态推断。行为路径和 blast radius 查询必须指定时间范围，避免 IP 复用制造虚假攻击链。

### 类型化 Graph 查询

首批查询语义包括实体邻域、时间范围内行为路径、共享证据、支持与反证、相似 Case、checkpoint 后变化和潜在影响范围。返回紧凑摘要、稳定引用、时间范围、来源、完整性和继续展开入口，不把整张图放入 Context。

底层可先使用关系数据库投影，未来迁移图数据库不改变查询契约和引用语义。

## R-07 选择性多 Agent 研究草案

> 状态：`confirmed-direction`。创建门、权限隔离、协作契约和按场景晋升均已确认；具体角色、模型与并发参数延后。

### Delegation Gate

默认使用单个 Central Investigator。只有子任务可独立定义、与主任务低耦合或可并行、需要隔离大量上下文、预期安全收益高于成本，且存在明确成功、停止和预算条件时，才允许创建 sub-agent。

Lead 先形成 Delegation Plan，声明子目标、范围、允许工具、证据入口、预算、权限和预期 Artifact。不能为维持“多智能体”叙事而强行拆分角色。

### sub-agent 权限

sub-agent 拥有独立 ContextFrame 和目标，默认只读授权引用并产生 Artifact。它不能修改 M0/M1、裁决 Case、生成 Incident 或执行动作，只能在隔离空间提出 Derived Claim。

Lead Investigator 负责比较、整合或拒绝结果。Action Risk Reviewer 只评估风险，不拥有授权权；角色模板不构成领域权威。

### Investigation Artifact handoff

协作只传 Investigation Artifact 与引用，不复制完整对话。Artifact 至少包含 objective/scope、method、findings、支持与反证引用、不确定性、开放问题、freshness/completeness、model/runtime 和成本。

Artifact 属于不可信调查产物，不是事实。Lead 必须能够沿引用复核关键 Claim。

### 按场景晋升

多 Agent 必须按 Case 类型与单 Agent 基线比较最终裁决、反证发现、无依据 Claim、时间、成本和恢复稳定性。只有证明净收益的场景才启用；无收益角色删除。

并发、预算、取消和重试由 Lead/Runtime 统一治理。sub-agent 冲突必须保留，禁止自动多数投票。

## R-08 持续学习脚手架研究草案

> 状态：`confirmed-direction-future-scope`。学习边界与晋升脚手架已确认，但持续学习不属于近期开发范围；当前只为未来保留正确契约。

### 四条独立学习链

Edge Model Learning 使用 canonical packet/flow 表示训练 TrafficLLM adapter；Central Investigator Improvement 使用 Case Eval 改进 runtime、prompt、工具和调查策略；Institutional Knowledge Promotion 将验证模式晋升到 M3；Deterministic Policy Evolution 独立版本化规则、RoutePolicy 与 label-to-signal mapping。

Central Case 摘要不能直接训练 Edge 模型，Edge 流量样本也不能直接成为 Central 长期知识。四条链可以共享证据引用和 Outcome，但不能共享未经转换的数据语义或晋升门。

### Learning Candidate 证据状态

候选采用 `Unverified`、`Corroborated`、`Outcome-Grounded` 和 `Benchmark-Approved` 状态。人工标注是一种证据来源，不自动成为真值；模型或 Agent 给自身输出生成的标签只能从 Unverified 开始。冲突候选与反例同时保留。

自动收集是默认入口，状态晋升依赖独立证据、处置结果或冻结基准，而不是来源身份。

### TrafficLLM-compatible materialization

Edge 训练候选必须在受控流量域将 Central corrected outcome、原始 Edge evidence reference、canonical packet/flow representation、task 和 label mapping 重新连接后生成。Central 不接收或保存原始 pcap。

若原始引用过期、授权不足或无法恢复训练时表示，该候选可以用于调查评估，但不能进入 Edge 模型训练。Materialization 保留数据、任务、模型和映射 lineage。

### 受控模型演进

生产模型禁止在线自更新。生命周期固定为 collect、trust grade、isolate、materialize、immutable dataset snapshot、train challenger、A/B/C evaluation、shadow/canary、promote immutable ModelPackage、monitor/rollback。

漂移、Correction 和新攻击只触发候选收集与评估。自动评估是默认路径，人工只处理冲突、高风险晋升和异常失败。

## 领域语言

### 检测与调查对象

**Observation**：包、流、窗口或统计观测，是传感器看到的材料，不含安全结论。

**Signal**：SVM、规则、IOC、OOD、行为模块或模型产生的弱结论，可相互冲突。

**RouteDecision**：Risk Router 基于风险、未知性、信息价值和预算选择的下一处理路径，不是安全分类结论。

**RoutePolicy**：确定性、可版本化的 Edge 资源与路径分配规则，不承担动作授权。

**Signal Fusion**：保留多源 Signal 的来源、支持、反证和不确定性，并判断 Event 准入的证据组合过程。

**Degradation State**：某项感知能力不可用或预算不足时，对缺失能力、原因和剩余保证的显式记录。

**EvidenceRequest**：Central 向 Edge 发出的类型化补证请求，受 Edge 隐私、资源、能力和 TTL 策略约束。

**System Scenario**：包含独立背景、完整攻击活动、系统级 ground truth 和环境变形的版本化评估资产。

**Evidence Debt**：因现场、数据或验证条件缺失而无法证实的能力声明和系统假设，必须显式保留且禁止越级宣传。

**Investigation Session**：独立于单次模型上下文的持久化调查执行状态，保存目标、假设、计划、证据引用、预算、checkpoint 和终止原因。

**Resolution Policy**：验证调查结果的证据、反证、必需字段和权限，并决定 Case 状态转换是否合法的确定性规则。

**ContextFrame**：为单次或单阶段推理按目标、引用、权限和预算编译的临时上下文视图，不是长期记忆。

**Evidence Capsule**：围绕一个引用按需展开的紧凑证据单元，包含来源、时间、完整性、支持/反证方向和后续引用。

**Derived Claim**：由规则、模型、关联算法或 LLM 推导的关系性主张，属于 Hypothesis Graph，未经验证不得作为事实关系。

**NetworkIdentity**：IP、域名、账号、证书等具有时间范围的网络身份标识，不天然等同于 Asset。

**Delegation Plan**：Lead 创建 sub-agent 前声明子目标、范围、工具、证据入口、预算、权限和停止条件的任务契约。

**Investigation Artifact**：sub-agent 交付的带支持/反证引用、不确定性、完整性和成本信息的调查产物，不是事实真源。

**Learning Candidate**：由 Correction、Outcome、漂移或困难样本形成的隔离学习候选，必须经证据分级、物化、评估和晋升门才能影响知识、策略或模型。

**Event**：edge 融合多个 Observation/Signal 后形成的结构化调查候选。当前 edge `Incident` 目标上应改称 Event。

**Case**：central 的调查工作空间，可包含多个 Event、假设、证据、动作和时间线。

**Incident**：Case 经调查确认后形成的真实、可行动安全事件。

**Action**：对观测、调查或防御状态的类型化改变请求。

**Outcome**：动作或 Incident 的后验结果，如恢复、误报、阻断成功或业务影响。

### 角色与服务

**Edge Detection Runtime**：当前 `edge-agent` 的目标概念。负责流量感知、路由、精判、融合、证据缓存与动作执行。

**Central Investigator**：主要认知 agent。负责主动调查、关联、裁决、行动建议与记忆更新。

**Edge Traffic Model**：TrafficLLM-aligned MiniCPM5-1B 领域模型，由共享内部服务提供，不是 central-agent 的认知模型。

**Central Reasoning Model**：central-agent 通过外部 API 调用的数十B至数百B能力模型，不是长期记忆真源。

**Agent Runtime**：模型调用、消息状态、工具循环、steering、compaction 和恢复的可替换执行底座。

**Domain Kernel**：探微拥有的 Event、Case、Incident、memory、graph、policy、action、audit 等领域真源。

## 目标系统拓扑

```text
operator -> console

traffic -> edge detection runtime
        -> SVM / rule / OOD / behavior signals
        -> Risk Router
        -> shared qualified edge traffic model when valuable
        -> Signal Fusion
        -> Edge Event

edge detection runtime -> central domain kernel
                       structured Event / evidence refs / report

central investigator -> central domain kernel tools
                     -> Investigation Graph / memory / edge follow-up
                     -> external large LLM API through egress policy

central investigator -> typed ActionIntent
                     -> Policy Engine
                     -> edge executor
                     -> action outcome / timeline / memory
```

## 两个模型平面与三层信任域

### 模型平面

| 平面 | 模型 | 职责 |
|---|---|---|
| Edge 感知平面 | TrafficLLM-aligned MiniCPM5-1B | packet/flow/window 的领域表示与精判 |
| Central 认知平面 | 外部强模型 API | 假设、调查、工具选择、关联、裁决与行动规划 |

Edge 模型不承担复杂 agent loop。Central 模型不重跑 edge 流量检测。

### 信任域

1. **内部流量感知域**：edge runtime 与受控共享 edge 模型服务。
2. **Central 认知与记忆域**：central-agent、Event/Case/Incident、graph、timeline。
3. **外部模型提供方**：`EXTERNAL_LLM_*` 指向的第三方或外部服务。

硬约束：

- 原始 pcap、raw bytes 和完整 payload 不进入 Central 认知存储；
- 原始流量不得进入外部 LLM；
- 内部 edge 模型只在部署方控制的安全域处理必要流量表示；
- edge → central 与 central → external LLM 是两个不同的数据契约；
- 外部 LLM 上下文需要独立出境策略，对 IP、域名、账号、资产标识和内部拓扑分级处理；
- 外部模型输出是推断，不是事实真源。

## Edge 目标检测架构

### 从硬级联转为多路径路由

当前硬级联使最终召回受 SVM 召回上限约束。目标架构：

```text
Observation normalization
  ├─ SVM anomaly score
  ├─ known rule / IOC
  ├─ asset and temporal baseline deviation
  ├─ OOD / novelty
  ├─ multi-flow behavior
  ├─ random audit sample
  └─ central follow-up policy
          ↓
Risk Router
  ├─ high risk -> immediate qualified-model analysis
  ├─ high uncertainty -> exploration queue
  ├─ behavior anomaly -> aggregate then analyze
  ├─ low risk -> statistics + audit reservoir
  └─ overload -> value-aware degradation
          ↓
Signal Fusion -> Edge Event
```

职责：

| 能力 | 目标职责 |
|---|---|
| SVM | 极低成本评分与调度，不再拥有永久丢弃权 |
| 规则/IOC | 高精度已知模式 |
| 基线/OOD | 环境偏离与未知候选 |
| 行为模块 | 多流、时序、实体关系 |
| MiniCPM5-1B Adaptation | canonical traffic representation 上的领域精判 |
| Signal Fusion | 保留分歧与来源，形成 Event |

低风险流量仍保留小比例审计样本，用于估计假阴性。若实验显示 SVM 无独立增益，允许移除。

### TrafficLLM 方法保真

新增上游信号只负责调度，不得假定 TrafficLLM 自动具备 OOD、行为图或 Case 推理能力。送入 TrafficLLM 的内容必须仍是其可理解、与训练一致的 packet/flow/window 表示。

| TrafficLLM 论文机制 | 探微要求 |
|---|---|
| 6B/7B 基座 | Reproduction 轨保留上游同级 reference；Production Adaptation 使用 MiniCPM5-1B |
| 流量领域 tokenizer | 保留，或以消融证明替代方案 |
| packet/flow 表示 | 训练、评估、运行时同源 |
| 双阶段训练 | 保留任务理解与流量模式适配的分离 |
| PEFT | 用于任务/环境适配 |
| Model_Update | 已有任务或环境漂移 |
| Model_Insert | 新任务、场景或标签 |
| 论文指标 | 作为方法复现证据，不冒充系统效果 |
| 探微新增机制 | 单独消融与归因 |

当前建立上游 faithful reference 与项目适配 MiniCPM5-1B 的效果—成本对照；固定 7/8B 目标已由 D-75 取代。

## Central 目标认知架构

### Security Domain Kernel 与 Agent Execution Kernel

目标采用双内核组合：

```text
Tanwei Security Domain Kernel
├─ Event / Case / Incident
├─ Evidence retrieval
├─ Investigation Graph
├─ Memory / timeline
├─ Policy Engine
├─ Action ledger
└─ Observability
          ↑ typed tools / events / checkpoints
Tanwei Investigation Harness
          ↑
pi-agent-core Agent Execution Kernel
├─ model/provider abstraction
├─ agent loop and message state
├─ tool lifecycle
├─ steering/follow-up
├─ context transform and compaction
└─ cancellation/recovery
```

pi-agent-core 真实承担 Agent 执行生命周期，不再只是 current runner 后的薄 adapter。Tanwei Investigation Harness 把 Context Compiler、类型化工具、Resolution Policy hooks、checkpoint 和审计接入 pi。Security Domain Kernel 保持 Event/Case/Incident 语义、事实写入规则、数据边界、Policy 和审计权威。

### 调查循环

```text
目标
→ 建立一个或多个 Hypothesis
→ 查看引用地图
→ 选择检索轴与最有价值的证据
→ 获取最小上下文
→ 判断支持、反驳或信息不足
→ 更新调查笔记与计划
→ 继续、补证、监控、裁决或弃权
→ checkpoint / compaction / resume
```

建议 Case 状态：

```text
New -> Triaged -> Investigating
                    ├─ AwaitingEvidence
                    ├─ Monitoring
                    ├─ Adjudicated
                    ├─ Escalated
                    └─ Failed
```

允许的裁决结果：`ConfirmedIncident`、`BenignExplained`、`FalsePositive`、`RelatedToExistingIncident`。

允许的非裁决结果：`InsufficientEvidence`、`ConflictingEvidence`、`OutOfScope`、`BudgetExhausted`、`DependencyUnavailable`、`MonitoringRequired`。

不允许因模型未给出结论而回退到 edge 标签并标记 resolved。

## 记忆与 JIT Context

### 五层记忆

| 层 | 内容 | 写入权 |
|---|---|---|
| M0 Evidence Ledger | 结构化观测、模型输出、规则命中、来源与版本 | edge/runtime；不可覆盖 |
| M1 Operational State | Case、关系、动作、回执、Incident 生命周期 | 确定性领域服务 |
| M2 Investigation Memory | 假设、计划、支持/反驳证据、checkpoint | central agent，可追加和修订 |
| M3 Institutional Knowledge | 已验证模式、调查策略、环境基线 | 经质量门晋升 |
| M4 Learning Candidates | correction、困难样本、漂移样本、伪标签 | 隔离保存 |

LLM 不能修改 M0；Hypothesis 不能伪装成 Evidence；摘要必须可追溯和重建；冲突证据同时保留；M2 不能直接晋升 M3/M4 真值。

### JIT Context

JIT Context 是从 M0–M3 为当前一步动态编译的临时工作集，不是长期记忆。

最小 Bootstrap Push：

```text
调查目标与当前状态
Case/Incident 标识
最新关键 Event
已确认事实与未解决问题
权限、预算和出境规则
可用工具
可探索引用地图
```

Agent 主动 Pull：实体邻域、时间片、证据胶囊、资产基线、相似 Case、反证、edge 补证和关系路径。

工具结果优先返回紧凑摘要和可展开引用。旧工具原始输出折叠为引用；关键发现写入 M2；阶段结束写 checkpoint；窗口临界时执行高召回 compaction，并检查事实、假设、待办一致性。

预算分离治理：token、调查时间/工具调用、edge 补证带宽、外部数据出境和动作风险。

## Investigation Graph

### 双平面

**Factual Graph**：从 Event、Evidence、资产、网络标识、动作记录确定性投影，可重建，LLM 不可直接修改。

**Hypothesis Graph**：保存 agent 的解释、支持、反驳和待验证关系，属于 M2，不能静默晋升事实。

最小节点：Event、Case、Incident、Evidence、Asset、NetworkIdentity、IOC、Behavior、Hypothesis、Action。

Factual Graph 关系只表达观测或权威领域关系，并携带 source refs、valid time、recorded time 和 completeness。带 confidence 的规则、模型、关联或 LLM 推断统一建模为 Hypothesis Graph 中的 Derived Claim，不得混入事实边。

NetworkIdentity 与 Asset 分离；身份绑定必须具有有效时间范围和来源，避免 NAT、DHCP 与标识复用制造虚假关系。

核心查询原语：

- `explore_entity_neighborhood`
- `trace_behavior_path`
- `find_shared_evidence`
- `find_counterevidence`
- `compare_time_windows`
- `find_related_cases`
- `estimate_blast_radius`
- `changes_since_checkpoint`

Event/Case Store 仍是事实真源，Graph 是检索投影。初期不预设专用图数据库；先以查询需求和规模证明必要性。

## 自主权与 Policy Engine

| 等级 | 能力 | 默认策略 |
|---|---|---|
| A0 | 感知和只读查询 | 完全自主 |
| A1 | 假设、计划、关联和调查 | 完全自主 |
| A2 | 临时观测调整 | 自动；TTL、预算、幂等、审计 |
| A3 | Case 裁决和 Incident 生成 | 满足证据与校准门时自动 |
| A4 | 限速、阻断、隔离和策略修改 | 仅预授权策略，近期不默认开放 |
| A5 | 不可逆或长期高风险动作 | 必须外部权威批准 |

近期目标到 A3；A4 只预留契约；A5 不交给 LLM 独立执行。

```text
LLM -> typed ActionIntent
    -> deterministic Policy Engine
    -> execute / reject / require approval
    -> outcome -> timeline and memory
```

LLM 说明想做什么与原因，Policy Engine 决定是否授权，edge 只执行白名单命令。

## 多 Agent

默认单个 Lead Investigator。仅当任务可独立分解、上下文需要隔离或高风险结论需要独立反证时创建 sub-agent。

初始候选角色：Evidence Researcher、Correlation Investigator、Hypothesis Critic、Action Risk Reviewer。它们只读优先，不能修改 M0/M1、裁决 Case 或执行动作。

协作采用 artifact/reference handoff：

```text
Lead 分配明确子目标
-> sub-agent 独立调查
-> 写结构化 Investigation Artifact
-> 返回 artifact reference
-> Lead 按需加载摘要或证据
```

Artifact 包含 objective、findings、supporting refs、contradicting refs、uncertainties、next steps、model 和 cost。

多 agent 必须与单 agent 基线比较调查成功率、反证发现率、延迟、token 成本和稳定性。没有显著收益的角色删除。

## 效果证据与验证体系

### 三级评估集

**A. TrafficLLM Reproduction Set**：证明论文方法在探微训练链仍成立。

**B. Engineering Generalization Set**：跨 pcap、capture session、时间、主机、家族、数据集和采集环境。

**C. System Scenario Set**：独立良性背景流量、攻击注入、多流和多阶段 Event/Incident。

切分必须按完整 pcap、session、攻击活动、家族、资产、时间或数据来源隔离，禁止随机流切分造成同源泄漏。

核心对照：SVM only、TrafficLLM only、原硬级联、新 Risk Router、上游 faithful reference、项目适配 MiniCPM5-1B 和组件消融。

指标分层：

| 层 | 指标方向 |
|---|---|
| Signal | precision、recall、macro-F1、校准 |
| Event | 事件召回、每 GB/TB 误报、证据完整率 |
| Case | 归属、误合并、漏合并、调查成功率 |
| Incident | 活动发现率、发现时间、错误处置率 |
| 系统 | p95/p99、吞吐、GPU、成本、降级 |
| 泛化 | 跨数据集、漂移、字段缺失、采样变化 |

证据声明：通过 A 只能声称复现方法；通过 B 可声称受控泛化；通过 C 可声称实验系统有效；未经真实 shadow deployment 不得声称生产环境有效。

## 纠错与持续学习脚手架

持续学习是受控模型演进，不是模型用自己的输出训练自己。

```text
Correction Candidate
-> provenance/trust grading
-> quality checks
-> Dataset Version
-> Challenger Model
-> A/B/C evaluation
-> Shadow/Canary
-> Model Registry promotion
-> monitor and rollback
```

反馈可信等级从高到低：可验证攻击/可靠标签、操作员确认、处置结果、central 高置信裁决、多 agent 一致、单模型自我纠正。后三级不能直接成为训练真值。

### TrafficLLM-compatible 回流

Central correction 只提供标签、裁决证据和可信等级。Edge TrafficLLM 训练样本必须通过 evidence reference 在可信训练区找回原始 canonical packet/flow representation，并生成与运行时同形的 stage-2 样本。

```text
edge evidence_id + canonical traffic representation + runtime versions
+ central corrected label + provenance
-> trusted materializer
-> TrafficLLM-compatible stage-2 record
```

Central rationale 可用于 central agent eval、调查策略和解释训练，不得替代 edge 流量输入。Stage 1 低频更新；Stage 2 吸收流量 correction；tokenizer 变更是高风险基础变更。

当前阶段只建设 schema、provenance、trust level、dataset/model version、challenger/champion、promotion 和 rollback 契约，不实施运行时自动训练。

## 当前到目标的差距

| 领域 | 当前基线 | 目标方向 | 主要缺口 |
|---|---|---|---|
| 产品定位 | 多 Agent 协作与异常检测 | 自主调查与响应 | 成功标准与威胁模型不足 |
| Edge 模型 | 0.8B adapter | 上游 faithful reference + MiniCPM5-1B 项目适配规格 | 学术证据断层、效果未知 |
| SVM | 硬初筛 | Risk Router 信号 | 假阴性不可恢复 |
| 行为分析 | 精判后融合 | 广覆盖时序/实体信号 | 单流正常组合异常可能丢失 |
| Event 语义 | edge Incident | Edge Event | 领域命名冲突 |
| Central loop | intent + 固定白名单 | hypothesis-driven investigation | 主动探索和恢复不足 |
| Context | 预组装 CaseViewBundle | hybrid JIT context | 引用地图、Write/Compress 不足 |
| Memory | cases/timeline/corrections | M0–M4 | 事实、假设、知识边界不足 |
| Graph | 规则关联摘要 | 双平面 Investigation Graph | 时间、来源、反证语义不足 |
| 动作 | observation actions | A0–A5 + Policy Engine | 授权层和风险模型不足 |
| 多 Agent | 多服务叙事 | 按需 sub-agent | 独立目标、上下文、artifact 不足 |
| 评估 | 契约 + 同分布模型指标 | A/B/C 证据 | 外部有效性不足 |
| 学习 | correction export | TrafficLLM-aligned controlled evolution | 输入语义与晋升门不足 |

## 分阶段迁移路线

### Phase 0：架构与证据基线

- 固化领域语言和硬约束；
- 明确当前能力声明边界；
- 建立 A/B/C 评估规范；
- 建立 TrafficLLM 方法保真矩阵。

### Phase 1：Edge 可信检测基线

- 复现上游 TrafficLLM-faithful reference；
- 修复数据切分和运行时输入一致性；
- 建立不可变 ModelPackage registry；
- 对照 faithful reference 与项目适配 MiniCPM5-1B；
- 得到可重复效果与成本基线。

### Phase 2：Edge 多路径检测

- SVM 降级为路由信号；
- 引入 Risk Router、审计采样、OOD 和行为信号；
- edge Incident 降级为 Event；
- 验证相对硬级联的真实增益。

### Phase 3：Central 领域内核

- 五层记忆；
- 新 Case/Incident 生命周期；
- Factual/Hypothesis 双平面图；
- Policy Engine；
- 外部 LLM 出境契约。

### Phase 4：Central Agentic Runtime

- 建立 TypeScript pi-agent-core Shadow Investigator；
- 以相同 Case Eval 对照 current runner，通过后替换；
- 接入 Tanwei Investigation Harness 与双 Session checkpoint；
- JIT bootstrap/pull；
- hypothesis、checkpoint、compaction；
- 弃权和可恢复调查。

### Phase 5：选择性多 Agent

- Lead Investigator；
- Evidence/Correlation/Critic/Action Risk sub-agent；
- artifact handoff；
- 单 agent 与多 agent 的效果—成本对照。

### Phase 6：持续学习脚手架

- TrafficLLM-compatible correction materialization；
- challenger/champion；
- 数据和模型 lineage；
- shadow/canary/promotion/rollback 契约。

每阶段完成必须同时满足：契约完成、针对性评估通过、相对上一基线有明确收益、失败与降级成立、文档声明不超过证据等级。

## 研究收敛状态与剩余证据

### R-01 检测承诺（confirmed-direction）

- 已确认双威胁面、可观测类型、Event/Incident 证据原则、模型标签边界、模型风险边界和不可信内容边界；
- 待现场事实补全后形成可执行威胁场景与验收矩阵。

### R-02 TrafficLLM 保真与模型规格（confirmed-direction）

- 已确认 Reproduction、Adaptation、Production 三条证据轨；
- 已确认五维方法保真清单、task-specific adapter 拓扑和 ModelPrediction 责任边界；
- D-32 的固定 7/8B 规格已由 D-75 取代；当前 Adaptation 基座固定为 MiniCPM5-1B；
- 已确认数据隔离、方法消融和不可变 ModelPackage 原则；
- Qwen 适配收益、校准和放行阈值留给后续实验与开发文档。

### R-03 Edge 多路径检测（confirmed-direction）

- 已确认 Risk Router 只分配资源、不裁决事实；
- 已确认五类互补感知职责、独立审计采样和保留冲突的 Signal Fusion；
- 已确认故障与过载必须显式降级，缺失精判不得改写为 `Normal`；
- 已确认确定性 RoutePolicy、类型化 Signal、过滤前行为覆盖和 Central 类型化补证边界；
- 算法、阈值、窗口和采样率留给后续实验与开发文档。

### R-04 外部有效性（confirmed-direction）

- 已确认 Method-Reproduced、Lab-Generalized、Scenario-Validated、Shadow-Validated 四级证据语义；
- 已确认系统效果采用安全覆盖、运营负担、证据质量与工程成本的约束优化；
- 已确认版本化 System Scenario 和 External Evidence Debt；
- 具体数据、阈值与 Shadow Pilot 方案留给后续实验和开发文档。

### R-05 Central Agentic（confirmed-direction）

- 已确认 Central Investigator 主导假设驱动调查路径；
- 已确认 Investigation Session 独立于 context，并采用调查语义工具与 capability catalog；
- 已确认 Resolution Policy、A0–A5 权限、可恢复失败和 outcome-based Agent Eval；
- 已确认 pi-agent-core Agent Execution Kernel 与探微 Security Domain Kernel 双内核，并采用 Shadow Spike 迁移门；
- R-05 上层方向已全部收敛。

### R-06 Context 与 Graph（confirmed-direction）

- 已确认 Context Compiler、ContextFrame、Reference Map 和 Evidence Capsule；
- 已确认先外化再压缩的 Context Metabolism，以及 trust/egress/completeness 约束；
- 已确认 Graph 可重建投影、Derived Claim 隔离、双时间与身份边界、类型化查询契约；
- 具体 token、检索、图存储和 compaction 算法留给开发阶段。

### R-07 多 Agent（confirmed-direction）

- 已确认默认单 Agent 与 Delegation Gate；
- 已确认 sub-agent 独立上下文、只读默认和 Investigation Artifact handoff；
- 已确认多 Agent 按 Case 场景相对单 Agent 证明净收益后晋升；
- 角色、模型规格、并发和预算参数留给 Agent Eval 与开发阶段。

### R-08 持续学习（confirmed-direction-future-scope）

- 已确认 Edge Model、Central Investigator、Institutional Knowledge 和 Deterministic Policy 四条独立学习链；
- 已确认 Learning Candidate 证据状态和 TrafficLLM-compatible materialization；
- 已确认生产模型禁止在线自更新，并采用 challenger、评估、shadow/canary、ModelPackage 晋升与回滚；
- 具体 retention、materializer、数据集和 promotion 参数留给未来开发计划。

## 跨主题一致性审计

> 状态：`passed`。已完成最终共同确认，本文已从 `active-draft` 晋升为 `converged-draft`。

审计结果：D-01～D-82 连续；79 项为当前已确认方向，D-06 被 D-32 收敛、D-32 又被 D-75 取代，D-29 被 D-78 取代。R-01～R-07 均为 `confirmed-direction`，R-08 为已确认的未来范围。MS-01 只剩里程碑依赖边处置与 Development Spec 重写，不改变其余已收敛架构方向。

跨主题不变量一致：Edge 本地闭环不依赖 Central；MiniCPM5-1B 只产生任务域内 ModelPrediction，确定性 runtime 才能映射 Signal；Central 不接收原始流量；pi-agent-core 负责 Agent 执行而不拥有安全事实；Investigation Session 独立于 context 与 pi transcript；Graph 是可重建投影；动作受 Policy Engine；学习候选隔离且生产模型不在线自更新。

剩余未知均属于 Evidence Debt：现场部署事实、真实误报与漏报、MiniCPM5-1B/TrafficLLM 增量收益、RoutePolicy 参数、Agent Eval 阈值、pi Shadow Spike 工程收益、图存储规模和未来学习 retention。它们必须通过实验、pilot 或开发阶段验证，不能继续用讨论替代证据，也不阻止目标架构收敛。

审计还清理了过期 N4、暂定检测承诺、拟晋升决策和 runtime-open 表述，并验证本地文档链接、决策编号、尾随空白和核心硬约束。

## 文档收敛计划

本文继续作为单一工作稿累积讨论结果。进入具体开发前，按以下路线晋升：

| 稳定内容 | 目标真源 |
|---|---|
| 产品定位、成功标准、非目标 | `docs/product/positioning.md` |
| 目标拓扑、模型平面、信任域 | `docs/architecture/overview.md` |
| Edge 多路径检测 | `docs/architecture/edge.md` |
| Central investigator、memory、JIT、graph、policy | `docs/architecture/central.md` 及必要的新专题文档 |
| 数据出境、Event、Case、Incident、Action | `docs/contracts/` |
| A/B/C 评估与模型放行 | `docs/operations/` 与 training 文档 |
| 阶段开发任务 | `docs/exec-plans/active-plan.md` 或阶段计划 |
| 难以逆转且有真实权衡的决定 | 后续 ADR |

晋升时必须把“已确认方向”转化为可测试契约；仍属待研究的内容不得写成当前事实。

## 变更记录

- `2026-08-04`：建立单文件工作稿，记录第一轮核心 grilling 的共同决策、差距、研究清单和迁移路线。
- `2026-08-04`：完成 R-01 威胁模型与检测承诺研究草案，引入双威胁面、N0–N4 覆盖等级、Event/Incident 证据原则和检测系统威胁。
- `2026-08-04`：确认统一双威胁面，并将其简化为产品/证据/验证视角，不新增运行时子系统；跨面路径进入端到端测试。
- `2026-08-04`：废弃混合语义的 N0–N4 草案，改用四种可观测类型，并将结论状态与严重度独立建模。
- `2026-08-04`：确认 Event/Incident 非对称门槛；领域层只保留最小证据不变量，复杂触发条件下沉到 Router/Policy。
- `2026-08-04`：确认 Model Label、Signal Claim、Incident Classification 三层边界；以版本化映射和 capability manifest 限制 TrafficLLM 标签的系统语义。
- `2026-08-04`：确认 TrafficLLM 的可信模型假设仅限方法复现；系统层纳入现实模型风险，v1 只落实最低可验证保障。
- `2026-08-04`：确认不可信内容与 Learning Candidate 边界；R-01 六项决策完成共同确认，状态晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-02 决策包 A：三条证据轨、五维保真清单、task-specific adapter 拓扑和 ModelPrediction 责任边界；增加上层建筑审视止损规则。
- `2026-08-04`：确认 R-02 决策包 B：当前固定 7/8B、数据证据边界、方法组件生产边界和不可变 ModelPackage；R-02 晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-03 决策包 A：Risk Router 权限边界、五类互补感知、证据保留式 Signal Fusion 和显式降级原则。
- `2026-08-04`：确认 R-03 决策包 B：确定性 RoutePolicy、类型化 Signal、过滤前行为聚合和类型化 Edge 补证；R-03 晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-04：四级证据语义、系统约束优化目标、版本化 System Scenario 和 External Evidence Debt；R-04 晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-05 决策包 A 的自主调查、持久化 Session 和语义工具；根据讨论重新打开 D-14，新增 pi-centered kernel 对照研究。
- `2026-08-04`：确认 R-05 决策包 B：Resolution Policy、A0–A5 自动化边界、可恢复失败和 outcome-based Agent Eval；仅 runtime/kernel 形态保留开放。
- `2026-08-04`：确认 R-06 决策包 A：ContextFrame、Reference Map、Evidence Capsule、Context Metabolism 和上下文安全完整性。
- `2026-08-04`：确认 R-06 决策包 B：Graph 可重建投影、Derived Claim 隔离、双时间与身份语义、类型化查询契约；R-06 晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-07：Delegation Gate、sub-agent 只读隔离、Investigation Artifact handoff 和按场景晋升；R-07 晋升为 `confirmed-direction`。
- `2026-08-04`：确认 R-08：四条独立学习链、Learning Candidate 证据状态、TrafficLLM-compatible materialization 和受控 ModelPackage 演进；标记为未来范围。
- `2026-08-04`：重新研究 pi 后关闭 D-14：采用 pi-agent-core Agent Execution Kernel 与探微 Security Domain Kernel 双内核，先经 Shadow Spike 再替换 current runner。
- `2026-08-04`：完成跨主题一致性审计，清理过期 N4、runtime-open、拟晋升和暂定状态表述；D-01～D-74 连续且目标语义一致。
- `2026-08-05`：最终共同确认通过，工作稿晋升为 `converged-draft`；下一阶段转入分期 roadmap 与逐期开发规格。
- `2026-08-09`：用户重新打开 Edge 模型规格并确认 MiniCPM5-1B；新增 D-75 显式取代 D-32，固定 MS-01 Adaptation 基座，不改证据、责任和失败边界。
- `2026-08-09`：确认 MiniCPM5-1B 本地无需量化；新增 D-76，canonical deployment 使用 BF16 base + 独立 LoRA + vLLM，量化与 merge 移出 MS-01 必经路径。
- `2026-08-11`：接受 TrafficLLM Alignment Review R1；新增 D-77，Representation v2、双向 flow aggregation 与 group resplit 必须先于 A10，CSIC 与 generic encrypted-flow adapter 分轨。
- `2026-08-12`：接受对 D-29 的重新定义；新增 D-78，明确 TrafficLLM 只提供可证伪的方法先验，探微拥有任务、表示与系统契约。表示和任务边界的细化转入 MS-01 开放研究，不提前冒充已决契约。
- `2026-08-12`：接受表示复审 R2；新增 D-79，固定一个 canonical observation 与多个 deterministic provider views 的分层，不强迫异构 producer 共用同一编码。
- `2026-08-12`：接受输出边界 R3；新增 D-80，adapter 保留 TrafficLLM 式 task supervision，但模型只拥有任务内预测；Signal、verdict 与 Incident 分别留给 deterministic mapping、fusion 与领域过程。
- `2026-08-12`：接受 adapter 拓扑 R4；新增 D-81，共享 MiniCPM5-1B 基座，按 USTC malware、Botnet、DoH 渐进增加任务 LoRA，各 adapter 独立晋升或拒绝。
- `2026-08-12`：接受 representation owner R5；新增 D-82，以独立无 ML 重依赖 Python 共享包作为 observation 与 provider view 唯一代码真源，Edge 和 training 共同消费。
