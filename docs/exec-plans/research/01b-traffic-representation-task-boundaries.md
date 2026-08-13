---
name: ms01-traffic-representation-task-boundaries
description: 复审探微自有流量表示、可监督任务边界与模型输出本体
type: research
status: resolved
updated_at: 2026-08-12
---

# MS-01 自有流量表示与任务边界复审

## 问题与决策影响

本研究回答三个会改变 MS-01 的问题：

1. 什么是由探微长期拥有的 canonical traffic observation，而不是某个模型的 prompt？
2. 现有 TrafficLLM 数据实际能监督哪些问题，不能主张哪些问题？
3. MiniCPM adapter 应输出什么；ModelPrediction、Signal、verdict 和 Event 分别由谁拥有？

这些问题未关闭前，不批准 [Development Spec v2](../development/01-edge-model-baseline-v2.md)，不重建全量训练数据，也不启动 A10 optimizer run。

## 已建立边界

- D-77 仍成立：观察单元从 packet 提升为有界双向 flow，保留方向、顺序和相对时间；CSIC 与 generic encrypted-flow 分轨。
- D-78 已接受：TrafficLLM 只提供可证伪的方法先验；探微拥有任务、表示和系统契约。
- 本文是 Accepted Target 的开放研究，不是 `docs/contracts/` Current Truth。
- 现有代码仍使用七个互斥分类标签；`PacketInfo` 仍未保存逐包方向。这是迁移基线，不是目标契约。

## 关键事实

### 当前实现冲突

| 事实 | 影响 |
|---|---|
| `classification_contract.py` 把 Malware、Exploit、C2、Scan、DDoS、Suspicious、Normal 设为互斥白名单 | 把任务标签、跨生产者 Signal 和最终结论压成一层 |
| `PacketInfo` 只有 timestamp、size、flags、payload、raw_data | endpoint canonicalization 后无法恢复每包方向 |
| benign HTTP guardrail 直接读 payload 文本 | “模型输入禁止 raw payload”不能被误写为“Edge 本地禁止解析 payload”；应改为本地结构化 evidence 路径 |
| 当前前端和 report 以 final label / incident 为中心 | 新本体需要显式兼容投影与迁移，不能只改训练 target |

### 数据可识别性

- 没有 TrafficLLM 数据集提供 packet 级黄金标签。CSIC 是 request 级，CW100-2018 是 session 级，其余主要是 capture、flow 或 stage 标签投影到 packet 行。
- 上游 95/5 是 packet-random split；USTC、Botnet、DoH 的代理 flow group 在 train/test 间重叠约 54.8%～67.5%。现阶段最多声明 `proxy-group-isolated`，不能声明 capture-isolated。
- 历史 `processed_data` 把 DoH benign/malicious 全部映射为 Suspicious，并生成无黄金依据的 confidence/rationale；不得继续作为 V2 输入或质量证据。
- 五字段投影把样本压缩到约 37～38 tokens，但同时丢失方向、时序和长度序列；低 token 成本不构成表示充分性。
- `Scan`、`DDoS`、通用 `Suspicious` 没有当前训练支持；DoH 不能自动等同 C2，App53 不能自动等同通用 Normal。

## 推荐的分层合同

```text
Local Capture Material
  -> Canonical Observation Contract
       -> deterministic provider views
            SVM FeatureView | LLM RenderView | ProtocolFacts | RuleFacts
       -> task-scoped ModelPrediction
       -> versioned label-to-signal mapping
       -> Signal Claim set
       -> deterministic Fusion / Verdict / Event admission
```

### 1. Canonical Observation Contract

持久对象推荐为规范化双向 flow，而不是 prompt 字符串或 SVM vector。稳定层只定义语义 schema 和不变量：

- flow header：L4、originator/responder 角色、packet/byte count、duration、截断状态与原因；
- packet sequence：稳定顺序、方向、frame/IP length、transport payload length、relative delta-time、TCP flags/window/header length 或 UDP length；
- provenance：capture/flow identity kind、缺失策略、schema version；
- forbidden model fields：absolute IP/MAC、wall-clock、frame/stream id、checksum、raw bytes/hex、raw payload/ciphertext。

协议解析器可以在 Edge 私域读取原始材料并产生 allowlisted `ProtocolFacts`；禁止的是原始敏感材料直接进入通用模型输入、Central 或外部 LLM。

### 2. Provider View

SVM 与 LLM 共享 canonical semantics，不强迫共享同一种编码：

- SVM 使用同一 observation 的确定性数值聚合；
- LLM 使用有界、版本化文本 renderer；
- rule/protocol producer 使用结构化 facts；
- 每个 view 的版本/hash 进入证据与 ModelPackage identity。

“所有模型共用一段字符串”会损害低成本模型；“每个模型各造一套原始输入”会制造 train/runtime skew。推荐方案是一个 canonical observation、多个受控 deterministic views。

### 3. Task 与 ModelPrediction

任务边界推荐定义为：

```text
Task = observation modality × security question × label ontology × supervision lineage
```

adapter 只输出任务域内预测，例如：

```json
{"task_id":"encrypted-malware-traffic/v1","raw_label":"virut","abstain":false}
```

校准分数属于独立 calibration profile，不把 SFT 自报 confidence 当真值。任务标签经版本化 mapping 转成一个或多个 Signal Claim；verdict 由 fusion 推导，Incident 只由 Central 领域过程形成。

## 候选任务边界

| 轨道 | 当前可支持的最窄主张 | 禁止扩张 |
|---|---|---|
| USTC encrypted flow | capture-associated malware family / benign application discrimination | 生产 malware 检测、跨环境泛化 |
| ISCX Botnet | botnet-scenario-associated traffic discrimination | 单流 C2 黄金真值 |
| DoHBrw | dataset-defined malicious/benign DoH discrimination | DoH 即 C2、全部 DoH 可疑 |
| CSIC HTTP | request-level HTTP exploit/benign evidence track | 与加密 flow 共用输入或 adapter |
| App53 | 已知良性应用 hard-negative / representation stress track | 通用 Normal 黄金样本 |
| DAPT | 隔离研究 | stage 标签直接投影为 packet/flow C2 |

是否将 USTC、Botnet、DoH 合并到一个 adapter，必须由任务混淆、数据规模和增量收益实验决定；不能仅因共享基座就假定共享输出本体。

## 方案裁决

### Representation

| 方案 | 裁决 |
|---|---|
| 单 packet 或旧五字段字符串作为长期契约 | 拒绝：信息不足且与 runtime flow 不同形 |
| 每个 producer 独立定义原始输入 | 拒绝：字段漂移、隐私和 parity 无法统一 |
| 一个 canonical observation + 多个 deterministic provider views | **已接受（R2）** |

### Model output

| 方案 | 裁决 |
|---|---|
| legacy 七类互斥 label | 拒绝作为目标：混合任务、Signal 与 verdict |
| 模型直接训练 `verdict + signal set` | 暂拒：现有数据没有联合多 Signal 与可信 verdict 黄金监督 |
| task-scoped `raw_label/abstain`，runtime mapping 为 Signal，fusion 推导 verdict | **已接受（R3）** |

legacy label 可以由确定性兼容 policy 生成，但不得反向约束新本体。

## A10 前最小证伪阶梯

1. E0：每 task 最多 256 flows 重建与分组统计；overlap、identity coverage 或 mapping conflict 失败即停。
2. E1：每数据集最多 100 flows 比较表示 profile；token p95 超 1536 或破坏 flow/direction 边界即停。
3. E2：最多 32 flows 验证 train/eval/runtime 从同一 canonical object 渲染一致。
4. E3：审计 forbidden fields；任一敏感字段进入模型输入即停。
5. E4：最多 32 flows、1 optimizer step，只验证 backward/save/reload/hash；不产生质量结论。

## 剩余决策

1. R2：**已接受**“一个 canonical observation + 多个 deterministic provider views”。
2. R3：**已接受** task-scoped ModelPrediction；模型不直接拥有 verdict。
3. R4：**已接受**渐进式任务 adapter；顺序为 USTC malware → Botnet → DoH，各自独立晋升或拒绝。
4. R5：**已接受**独立轻量 Python 共享包作为 Representation owner；Edge 与 training 共同依赖，禁止复制 schema。
5. R6：**移交 MS-02 激活前裁决**。它不改变 MS-01 的数据、表示、任务或训练门，不阻塞本阶段实施。

R2～R5 已关闭，R6 已移交；本 Research Artifact 转为 `resolved`。下一步由 Lead 据此重写并批准 MS-01 Development Spec v2。

## Decision Log

- `2026-08-12`：R2 accepted。canonical observation 是 Tanwei 自有语义与隐私真源；FeatureView、RenderView 与 ProtocolFacts 是绑定版本/hash 的 deterministic provider views。
- `2026-08-12`：R3 accepted。训练层保留 TrafficLLM 的 task-specific label supervision；Tanwei 增加 abstain、独立 calibration、label-to-signal mapping 与 fusion，模型不直接训练系统 verdict。
- `2026-08-12`：R4 accepted。共享 MiniCPM5-1B 基座与训练脚手架，任务 LoRA 按 USTC malware、Botnet、DoH 渐进交付；后一个 adapter 不阻塞前一个完成，统一多任务 adapter 只保留为后续 challenger。
- `2026-08-12`：R5 accepted。canonical observation、schema invariants 与 provider views 进入独立轻量 Python 共享包；禁止 ML 重依赖和 Edge/training 双份字段真源。
- `2026-08-12`：R6 不作为 MS-01 blocker；MS-01-G0 与 MS-02 Signal/Router 的依赖边移交 MS-02 激活前裁决。研究关闭。

## 证据索引

- `services/edge-agent/app/classification_contract.py:22-38,41-95`
- `services/edge-agent/app/flow_processor.py:24-118`
- `services/edge-agent/app/classification_guardrails.py:99-112`
- `training/TrafficLLM/preprocess/preprocess_utils.py:8-19,65-141`
- `training/TrafficLLM/preprocess/packet_data_preprocess.py:108-137`
- [TrafficLLM Alignment Review](01a-trafficllm-alignment-review.md)
- [MS-01 Validation](../validation/01-edge-model-baseline.md)

## Remaining uncertainty

- 缺少 raw pcap/capture id，无法建立 capture-isolated holdout 或验证部分 flow 标签归属。
- originator/responder 只能是 first-observed 语义，不能冒充 client/server 真值。
- 任务拆分后的样本有效规模、1B 模型的多 adapter 成本和跨任务负迁移仍需有界实验。
