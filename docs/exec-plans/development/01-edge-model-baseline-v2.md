---
name: ms01-edge-model-baseline-development-v2
description: MS-01 canonical flow observation、USTC-first 任务 adapter 与 ModelPackage 实施合同
type: development-spec
status: approved
updated_at: 2026-08-12
---

# MS-01 Development Spec v2：MiniCPM5-1B 可信任务 Adapter

## 状态与授权

本 Spec 由 [MS-01 Research](../research/01-edge-model-baseline.md)、[TrafficLLM Alignment Review](../research/01a-trafficllm-alignment-review.md)和[表示与任务边界复审](../research/01b-traffic-representation-task-boundaries.md)约束，取代[旧 Spec](01-edge-model-baseline.md)未实施的训练路径。

状态为 `approved`，授权按本文顺序实施：

```text
shared observation package
-> USTC flow snapshot
-> local E0-E4
-> ModelScope A10 USTC pilot/candidate
-> ModelPackage accept or reject
```

批准不代表模型有效、adapter 可默认启用或 Current Truth 已改变。Botnet、DoH 只在 USTC adapter 独立完成后逐个启动；TrafficLLM 全任务复现不是 MS-01 完成条件。

## 已接受决策

- D-75：唯一 adaptation 基座为 `openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca`。
- D-76：BF16 基座 + 独立 LoRA；本阶段不 merge、不量化。
- D-77：A10 前建立双向 flow representation 与 group resplit；CSIC 分轨。
- D-78：TrafficLLM 是可证伪的方法先验，不拥有 Tanwei 的任务或系统契约。
- D-79：一个 canonical observation 派生多个 deterministic provider views。
- D-80：adapter 只输出 task-scoped ModelPrediction；mapping 产生 Signal，fusion 推导 verdict。
- D-81：共享基座，USTC malware → Botnet → DoH 渐进任务 LoRA，各自独立晋升或拒绝。
- D-82：独立无 ML 重依赖 Python 包是 representation 唯一代码真源。

## 可验证结果

本阶段首先交付一个可被明确接受或拒绝的 USTC malware-task ModelPackage：

- train/eval/runtime 从同一 canonical observation 生成各自 deterministic view；
- packet rows 聚合为有界双向 flow，方向、顺序、相对时间和缺失状态可审计；
- split 不继承上游 packet-random train/test，代理 group overlap 为 0；
- 训练 target 是任务内 label/abstain，不伪造 verdict、Signal、confidence 或 rationale；
- candidate 相对 base-only 和简单基线有冻结评估结果；
- exact base、adapter、task ontology、representation、dataset snapshot 和 calibration profile 强绑定；
- 本地 BF16 静态 LoRA 可加载、可禁用、可回滚。

“拒绝 candidate”是有效完成结果，不允许通过改 test、放宽门或切换模型冒充成功。

## 当前事实与迁移差异

### 已验证基线

- 旧 G0 证明 MiniCPM5-1B 在 RTX 4060 上可完成一次 BF16 LoRA backward/save/reload，只是 mechanics 证据。
- 当前 Edge 按双向 endpoint 聚流，但 `PacketInfo` 不保存每包方向；现有五字段 serializer 与目标不一致。
- 当前分类合同仍是七个互斥 label；guardrail、report 和 console 仍消费 legacy final label。
- TrafficLLM 大部分 JSONL 行是 packet 单元，监督多由 capture/scenario 标签投影而来；不存在 packet 级黄金标签。
- 上游 train/test 是 packet-random split；USTC/Botnet/DoH 的代理 flow group 重叠约 55%～68%。
- 历史 `training/tanwei-adapter-tran-log/processed_data` 存在 DoH 误映射和合成 confidence/rationale，不得进入 V2。
- 仓库当前没有 Python workspace；Edge Docker build context 只含 `services/edge-agent`，不能直接消费根级共享包。

### 迁移形状

```text
current packet rows + service-local flow fields + legacy label
-> target tanwei_traffic canonical observation + provider views
-> USTC task-scoped ModelPrediction
-> deterministic legacy compatibility projection
-> accepted/rejected immutable ModelPackage
```

目标内容在 Validation 通过前仍属于 Execution，不写入 `docs/contracts/` 或当前 Edge 架构真源。

## 范围与非目标

### 范围

- 根级 `tanwei_traffic/` 纯 Python 包：schema、invariants、identity、renderer、numeric view、forbidden-field validation；
- Edge ingest 保存 direction/order/delta-time 所需元数据，并从共享对象生成 LLM view；
- USTC packet rows 流式聚合、代理 identity、8:1:1 deterministic group split、snapshot manifest；
- USTC malware task ontology、ModelPrediction schema、abstain 与 legacy compatibility mapping；
- MiniCPM5-1B BF16 LoRA 本地 mechanics、A10 pilot/candidate、冻结 evaluator；
- 不可变 ModelPackage、静态 LoRA 部署、base-only rollback；
- 为根级共享包调整 Edge Docker build context，并继续执行容器重依赖禁入测试。

### 非目标

- 不训练统一七分类或 `verdict + signal set`；
- 不把 DoH 映射为 C2，不把 App53 当通用 Normal；
- 不在 USTC 完成前训练 Botnet/DoH；
- CSIC HTTP、DAPT、Tor/VPN、网站指纹及 TrafficLLM 全任务复现不进入本交付；
- 不在 MS-01 实现 Signal Fusion、Risk Router 或 Incident 新本体；
- 不用 raw payload、IP/MAC、wall-clock、stream id 或 packet hex 提升指标；
- 不以同源随机切分、旧 G0 或训练 loss 声称生产效果。

## 共享 Observation 合同

### 包与依赖

唯一 owner 为仓库根 `tanwei_traffic/`：

```text
tanwei_traffic/
  __init__.py
  schema.py
  identity.py
  views.py
  validation.py
```

约束：

- 只使用 Python 标准库和轻量 dataclass/typing；禁止 torch、transformers、pandas、scapy；
- training 与 Edge 均导入 `tanwei_traffic`，不得复制字段列表或另写 renderer；
- Edge Docker build context 改为仓库根，Dockerfile 只复制该包与 Edge 自身文件；不得把 training/data/artifacts 带入镜像；
- 容器合同测试同时保护重依赖禁入和 COPY 范围。

### Canonical FlowObservationV2

稳定语义最少包含：

```text
schema_version / sample_id
task_id / source_dataset / source_label / label_provenance
capture_identity_kind / capture_identity / flow_identity
flow_header
packets[]
protocol_facts
truncation / missingness
```

`flow_header`：L4 protocol、originator/responder role、packet count、total bytes、duration、截断状态与原因。

`packets[]`：稳定 index、`o2r|r2o|unknown`、frame/IP length、transport payload length、relative delta、TCP flags/window/header length 或 UDP length，以及逐字段 missingness。

originator 是 first-observed endpoint，不宣称 client/server 真值。训练排序缺失、时间并列、UDP 无 stream 等情况必须显式记录策略。

### 字段边界

默认禁止进入任何模型 view：

- absolute IP/MAC、wall-clock；
- frame number、stream id、capture path；
- checksum、raw bytes、packet hex、ciphertext；
- raw payload、完整 HTTP body；
- prompt、模型输出、环境信息。

这些字段可在 Edge 私域用于 grouping/provenance。协议解析器可读取本地 payload 并生成 allowlisted `ProtocolFacts`；这不授权 raw 内容进入模型、Central 或报告。

### Deterministic views

- `LLMRenderView/v1`：有界结构化文本；保留 flow/packet boundary、direction、relative delta、length、flags 和 missing/truncation。
- `SVMFeatureView/v1`：同一 observation 的确定性数值聚合；本阶段只建立合同与测试，不切换生产 SVM 模型。
- `ProtocolFacts/v1`：本地解析产生的 allowlisted structured facts；MS-01 不扩建完整协议解析器。

每个 view 的 version/hash 进入 snapshot 与 ModelPackage identity。parity 的含义是 training/runtime 对同一 canonical object 产生相同 LLM bytes，不是所有 producer 共用同一编码。

## USTC 数据与任务合同

### 监督边界

首个任务固定为 `encrypted-malware-traffic/v1`。输入来自 USTC flow observation；输出只允许：

```json
{"task_id":"encrypted-malware-traffic/v1","raw_label":"virut","abstain":false}
```

- `raw_label` 属于版本化 USTC task ontology；
- 无法解析或不在 ontology 时必须 abstain/fail closed；
- SFT 不训练 confidence、rationale、evidence_signals、verdict 或 Incident label；
- adapter 输出经版本化 mapping 转成模型 Signal，legacy label 只是临时兼容投影；
- calibration 在冻结 validation 上独立产生，不使用模型自报 confidence。

### 聚合与 identity

```text
upstream USTC train + test packet rows
-> bounded streaming parse
-> sanitize
-> bidirectional canonical flow aggregation
-> order/direction/missingness materialization
-> deterministic group split
-> split 内平衡/采样
-> immutable snapshot
```

identity 优先级：capture/session identity（若存在）→ dataset + capture proxy + transport stream + unordered endpoints + protocol → `identity_unavailable`。当前证据上限只能写 `proxy-group-isolated`。

默认 8:1:1 split；seed、hash、identity schema、drop reasons 和 ontology version 写入 manifest。同 flow/capture proxy/已知近重复不得跨 split。先 split 后平衡，test 在 optimizer run 前冻结。

## 训练方法与成本门

### 固定训练拓扑

- exact MiniCPM5-1B revision；fresh LoRA；BF16；SDPA；gradient checkpointing；
- target modules：q/k/v/o/gate/up/down projection；
- 初始 rank 16、alpha 32、dropout 0.05、lr `2e-4`、cosine、warmup ratio 0.03；
- `assistant_only_loss=true`、`enable_thinking=false`、deterministic decode；
- 不先改 tokenizer、不做 stage1、不做 QLoRA、不续训旧 Qwen adapter。

参数是首轮 profile，不是不可修改的架构决策；任何变更必须在 optimizer run 前形成新 profile/hash，不能训练后追调 test。

### 实验阶梯

| Gate | 上限 | 证明内容 | Hard stop |
|---|---:|---|---|
| E0 local data | 每 label ≤256 flows，0 step | aggregation、identity、split、manifest | overlap、mapping conflict、identity coverage 未达预注册门 |
| E1 token audit | ≤100 flows/label ×候选 view | renderer 字段与 max packets | token p95 >1536 或破坏方向/边界 |
| E2 parity | ≤32 flows | train/eval/runtime bytes 一致 | 任一 mismatch |
| E3 leakage | E0 全 rendered input | forbidden fields 不进入模型 | 任一泄漏 |
| E4 local mechanics | ≤32 flows，1 step | backward/save/reload/hash | >10min、>2 step、OOM、NaN、hash mismatch |
| G1 A10 pilot | ≤256 flows/label，50–100 steps | eval/resume/吞吐/显存/成本 | >3M tokens、>2h、OOM×2、NaN、resume failure |
| G2 learning curve | 256→1000→2500 flows/label | 边际收益停止点 | 连续一档无预注册增益 |
| G3 candidate | 已选最小数据档，≤1 epoch | 单一 challenger | >20M tokens、>4h、quota 90%、契约回归 |

任何 A10 optimizer run 必须晚于 E0～E4 全部通过和 A10 environment preflight。禁止为了用完免费时长扩大训练。

## 评估与晋升

冻结 evaluator 同时运行 base-only、adapter、majority/rule baseline；至少报告：

- task label macro-F1、per-label precision/recall、confusion matrix；
- abstain coverage 与 selective risk；
- benign false-positive rate；
- unseen family/source slice（证据允许时）；
- proxy-group isolation、identity coverage、dropped reasons；
- tokens/flow、truncation、latency、VRAM、throughput 和 wall-clock；
- schema/parser validity 与 base-only rollback。

阈值在 G1 前写入冻结 evaluator 配置。若数据不支持 unseen/capture-isolated 声明，报告 `unsupported`，不得用随机 packet 指标代替。

USTC candidate 只有同时通过数据、契约、效果、资源和回滚门才可成为 accepted ModelPackage。未通过则记录 rejection；Botnet 不得被用来掩盖 USTC 失败。

## ModelPackage、部署与兼容

ModelPackage 至少绑定：

```text
base id/revision/hash + tokenizer/chat-template
adapter weights/config/hash + task ontology
observation schema + view version/hash + field policy
dataset snapshot + split/identity report
trainer/evaluator profile + calibration/abstention profile
environment lock + metrics + known limitations
```

部署仍使用本机 BF16 base + static LoRA，adapter 默认关闭。加载时任一 identity mismatch 都拒绝 adapter 并回退 base-only/当前稳定路径。

legacy runtime 迁移采用 compatibility mapping，不在本阶段删除七标签 parser/report/console 字段。模型服务 transport 可继续 OpenAI-compatible，但 payload 的任务选择和返回 schema 必须受 capability manifest 约束。

## 失败、安全与回滚

- 数据 identity 不足、split overlap、mapping conflict、hash drift：停止，不训练；
- parser/view schema 不一致或 forbidden field 泄漏：停止，不降级为旧五字段；
- A10 不可用或 quota 不足：暂停，不自动切换付费云；
- adapter 低于效果门：拒绝 candidate，不修改门；
- runtime/package mismatch：adapter readiness 失败，保持默认关闭；
- 所有输出写新 experiment directory，不覆盖 base、旧 checkpoint 或 accepted package；
- 共享包迁移失败时回滚 Docker context/import 与 Edge metadata 扩展，现有 runtime 保持可运行。

## 实施工作包

1. **WP0 Shared package**：建立 `tanwei_traffic/` schema、identity、views、validation 与纯依赖测试。
2. **WP1 Edge materialization**：保存 packet direction/relative timing，生成 canonical observation；不切 SVM。**已完成 mechanics**。
3. **WP2 USTC snapshot**：流式聚合、task ontology、proxy grouping、8:1:1 split、manifest。**已完成 E0**。
4. **WP3 Prediction contract**：task-scoped raw label/abstain、mapping、legacy compatibility 与 parser tests。**training/evaluator 合同已完成；runtime cutover 延后**。
5. **WP4 Local E0–E4**：token/parity/leakage/单步 mechanics；更新 Validation。**已通过**。
6. **WP5 A10 G1**：environment/quota preflight、50–100 steps、强制 resume、base/adapter 对照。
7. **WP6 Learning curve/candidate**：按边际收益停止，生成唯一 USTC challenger。
8. **WP7 ModelPackage/deployment**：不可变工件、本机 BF16 静态 LoRA、readiness/soak/rollback。
9. **WP8 Independent Validation**：接受或拒绝，随后才决定是否创建 Botnet adapter 子计划。

WP0→WP4 串行保护语义；测试可在每个 WP 内并行。WP5 以后不得与 dataset/ontology 修改并行。

## 验证命令

实施阶段至少执行：

```powershell
& .venvs\train\Scripts\python.exe -m pytest tests\training_adapter_pipeline -q
& .venv\Scripts\python.exe -m pytest services\edge-agent\tests -q
& .venv\Scripts\python.exe -m pytest tests\test_container_slimming_contracts.py tests\test_harness_contracts.py -q
git diff --check
```

跨服务兼容完成后运行：

```powershell
.\scripts\test.ps1
```

GPU、A10、效果、soak 与 rollback 证据写入 [Validation](../validation/01-edge-model-baseline.md)。CPU 测试通过不能替代这些证据。

## 完成条件

- 共享 observation 包、Edge/training materialization 与 Docker build chain 通过；
- USTC snapshot 可重放，proxy group overlap=0，identity limitation 明示；
- E0～E4 与 A10 preflight/pilot/candidate 证据可复现；
- task-scoped prediction、mapping、legacy compatibility 和 forbidden-field tests 通过；
- ModelPackage identity、readiness、soak 和 rollback 通过；
- candidate 按冻结门 accepted 或 rejected；
- Current Truth 只晋升实际验证通过的行为，残余项进入 debt/下一任务。

## Decision Log

- `2026-08-11`：R1 / D-77 accepted；旧五字段与 packet-random split 失去 candidate 证据资格。
- `2026-08-12`：D-78～D-82 accepted；Tanwei 自有 observation、task prediction、渐进 adapter 与共享包 owner 固定。
- `2026-08-12`：R6 移交 MS-02，不阻塞 MS-01；本 Spec 重写为 USTC-first，并批准 WP0～WP8 顺序实施。
- `2026-08-12`：WP0～WP4 / E0～E4 通过；修复 no-think template parity、warmup schedule、validation dataset 和 USTC-only launcher。下一执行门为 A10 G1。
