---
name: ms01-trafficllm-alignment-review
description: TrafficLLM 论文、发布代码与 Tanwei MS-01 训练架构的主 agent 独立复审
type: research
status: resolved
updated_at: 2026-08-11
---

# MS-01 Research Addendum：TrafficLLM 上层哲学与训练架构对齐复审

## 决策问题

在 MiniCPM5-1B、独立 LoRA、ModelScope A10 24GB 和 Edge 本地闭环已经确定的前提下，Tanwei 应迁移 TrafficLLM 的哪些承重设计，哪些只能作为待复现实验，哪些不适合产品目标？现有五字段训练表示、单标签 adapter 和上游 packet train/test 能否直接进入 A10 pilot？

当前答案：**不能直接进入 A10 pilot**。问题不在 A10 配置，而在表示、样本单元、任务本体和评估隔离尚未成立。继续训练只会更快地拟合错误实验。

## Research Brief 与边界

- observed revision：`676c5bb3e2f678277045e88fd5ad8ccb26e6d29f`；worktree 含正在实施的 MS-01 变更，本研究不回滚、不改产品代码。
- 一手材料：本地完整论文 `training/TrafficLLM/docs/TrafficLLM.md`、发布代码 `training/TrafficLLM/`、本地 TrafficLLM 数据镜像、Tanwei 当前训练与 Edge runtime 源码。
- 研究由主 agent 独立完成；先前未返回的 subagent 结果不作为证据。
- 大数据只做 manifest、文件元数据、首行样例、每源前 100 条 tokenizer 统计和每 split 前 10,000 条分组统计；未全文读取 1GB 级 JSONL。
- 本工件是 Research，不授权修改分类契约、Flow 数据结构、训练代码或生产 adapter。

## 1. 先分清 TrafficLLM 的论文方法与发布实现

| 维度 | 论文主张 | 本地发布代码事实 | 可用结论 |
|---|---|---|---|
| traffic representation | 从 raw traffic 提取 packet/flow 异构元数据，保留字段关系；检测时称会 mask Ethernet、IP 和 port | `packet_data_preprocess.py` 导出大量字段、地址、端口和最多 1000 字符 payload；未找到检测 mask 实现 | “结构化高熵表示”是方法核心；发布预处理不能直接当隐私安全实现 |
| domain tokenizer | 专用 BPE 将语言和流量映射到统一 token space，并报告明显压缩 | `traffic_tokenizer.py` 只训练独立 SentencePiece 文件；训练和推理仍从 base model 加载原生 tokenizer | tokenizer 消融结论不可由发布训练链复现；Tanwei 不应先改词表 |
| dual stage | stage1 理解自然语言任务，stage2 学 task-specific traffic pattern | stage1、stage2 分别从同一 base 训练独立 P-Tuning adapter；推理先用 NLP adapter 路由，再覆盖为 task adapter | 这是“任务控制面 + task adapter 数据面”，不是 stage1 checkpoint 继续训练 stage2 |
| EA-PEFT | 冻结共享 base，按任务维护可更新/插入 adapter set | `ea-peft.py` 把已读取的行列表拼接进命令字符串；update/insert 存在性断言反向，insert 还会 mkdir 已存在目录 | adapter registry 哲学成立；发布脚本不能作为可运行实现 |
| sampling/split | 每类最多 5000 flows，8:1:1 | 发布 `preprocess_utils.py` 默认每类 100 条、随机 95:5；粒度是 packet 行 | 论文指标不能替代 Tanwei 自己的 group split 和重放证据 |
| evaluation | 10 场景、unseen、企业评估 | 发布 `evaluation.py` 只取 test 前 1000 条，报告 weighted precision/recall/F1，检测使用采样生成 | 可参考任务覆盖；不能把 headline F1 当 Tanwei 预期值 |
| threat model | 模型、部署环境受信，不讨论参数/输出对抗 | 无输出契约、provenance、失败封闭和产品级 rollback | Tanwei 必须保留更强的 guardrail、审计和失败语义 |

因此，TrafficLLM 对 Tanwei 的价值主要是**设计原理**，不是可直接执行的训练仓库。

## 2. TrafficLLM 真正的“上层建筑”

### 2.1 表示先于模型规模

TrafficLLM 的首要命题不是“LLM 能看五元组”，而是把异构流量字段组织成有语义边界的序列，使模型能学习字段间关系。字段名、值、packet 边界、flow 边界和任务指令共同构成表示。

由此得到第一原则：

> 模型只能学习 serializer 保留下来的可识别结构。删除承载攻击行为的方向、时序、长度序列和协议结构后，再大的训练集也不能恢复这些信息。

### 2.2 任务语义与流量模式分层

TrafficLLM stage1 识别“用户要做哪种任务”，stage2 adapter 只学习该任务内部的 traffic→label 映射。其通用性来自共享 base 与统一表示，不来自把所有标签压进一个互斥分类头。

这解释了 `Virut`、`Neris` 在 Malware Detection 与 Botnet Detection 中并不矛盾：同一流量可以同时具有 malware family 与 C2/botnet behavior。Tanwei 把 Malware、C2、Exploit 压成单个互斥 `label` 后，才人为制造冲突。

### 2.3 通用 base，局部可替换能力

EA-PEFT 的承重思想是：

- base 提供共享语言/表示能力；
- adapter 承载任务和环境增量；
- 新任务插入与旧任务更新不要求全模型重训；
- adapter 必须可注册、版本化、比较和回滚。

但 adapter 并非脱离 base 独立存在。任何 adapter 都绑定模型架构、模块名、tokenizer 和 base revision；base 升级后必须重新训练或通过完整兼容资格验证，不能假设旧 adapter 可直接复用。

### 2.4 “通用性”是有边界的

论文证据来自 6B/7B 级模型、任务专属 adapter、特定公开数据和受信部署。它没有证明：

- 1B 模型在 Tanwei 标签体系上有同等能力；
- 单一 coarse-label adapter 能复现多任务结果；
- packet-random split 能代表新网络泛化；
- 不含 payload/方向/时序的五字段表示足够；
- 生成能力对 Tanwei 当前检测闭环有正收益。

## 3. Tanwei 当前方案的结构性偏差

### 3.1 五字段不是保真表示

当前 dirty worktree 的 `sanitize_flow_text()` 只保留：

```text
ip.len, ip.proto, src_port, dst_port, tcp.flags
```

它删除了 TrafficLLM 赖以学习关系的大部分信息，也删除了 encrypted traffic 经典的 packet direction、inter-arrival time、长度序列、window/payload length 和上层协议结构。

使用 MiniCPM5 原生 tokenizer，对 USTC、Botnet、DoH 各自前 100 条做有界统计：

| 数据集 | 上游 raw fields mean / p95 tokens | 当前五字段 mean / p95 | 无 payload 的 compact rich fields mean / p95 |
|---|---:|---:|---:|
| USTC | 1119.4 / 1467 | 37.8 / 40 | 106.0 / 122 |
| Botnet | 1757.1 / 3991 | 38.3 / 40 | 107.6 / 116 |
| DoH | 822.2 / 1252 | 37.3 / 38 | 108.5 / 113 |

结论不是回到 raw payload。存在第三条路：约 100 token/packet 的结构化无 payload 表示，保留协议、长度、方向/时序和 TCP/UDP 行为；10 packet flow 仍可在约 1K～1.5K token 内完成。

### 3.2 runtime 已经丢失双向方向

`FlowProcessor` 为合并双向 flow 会排序 endpoint，但 `PacketInfo` 不保存每个 packet 相对 canonical flow 的方向。`flow_to_text()` 又对每个 packet 重复相同端口，只变化 size 和 flags。

这导致 runtime 无法表达：

- client→server 与 server→client；
- signed packet length / direction sequence；
- request/response burst；
- 每包 delta time；
- 单包相对 flow 的角色。

这不是 serializer 文案问题，而是 runtime 数据结构在 serializer 之前已经丢失信息。

### 3.3 训练样本是 packet，runtime 样本是 flow

本地 TrafficLLM JSONL 每行是一个 packet。当前 `prepare_dataset.py` 将同 group 后续 packet 当 duplicate 丢弃，没有聚成 flow；runtime 却输入最多 10 packet 的 flow。

因此所谓“去重”实际执行了：

```text
packet rows -> 每组随机保留一个 packet -> 训练
runtime flow -> 10 packets -> 推理
```

这仍是明显 train/serve skew。

### 3.4 上游 train/test 存在 flow 泄漏

用 `hour bucket + transport stream + canonical unordered endpoints + protocol` 对每个 split 前最多 10,000 条做有界代理统计：

| 数据集 | train canonical groups | test canonical groups | train/test 重叠 groups | test overlap 比例 |
|---|---:|---:|---:|---:|
| USTC | 4549 | 1656 | 908 | 54.8% |
| Botnet | 3841 | 785 | 490 | 62.4% |
| DoH | 3833 | 1616 | 1091 | 67.5% |

该 key 仍是缺失 capture id 时的代理，不能证明所有重叠都是真实同 flow；但比例足以否定“上游 test 可直接作为独立 holdout”。

现有 Tanwei group key 还保留 src/dst 原方向，反向 packet 会成为另一组；它只能挡住部分泄漏。

### 3.5 一个 adapter 混入两种不兼容模态

- USTC/Botnet/DoH/App53 是 packet metadata/ciphertext 类输入；
- CSIC 是 `method + URL + body` 的 HTTP request 语义输入；
- Edge 当前 `flow_to_text()` 不生成 CSIC 这种表示。

把 CSIC `Exploit` 与 encrypted packet 任务放入同一 adapter 会让模型训练时看到运行时永远不可能出现的模态。HTTP/WAD 只有在 Edge 建立对应本地 parser 与独立 capability route 后才有生产意义。

### 3.6 当前 trainer 还不是 candidate harness

当前 trainer 已正确采用 exact base、BF16 LoRA、assistant-only loss、adapter-only save 和 hard resource cap，但仍有以下 G1 blocker：

- `warmup_ratio` 被传给 `warmup_steps`，语义错误；
- `eval.jsonl` 不进入 Trainer，训练中无 eval loss、无 best checkpoint；
- cloud wrapper 只做 adapter 后评估，没有同 split 的 base-before 对照；
- 文档要求的强制中断/resume 没有被 wrapper 自动验证；
- gold 输出的大量固定 JSON token 稀释 label 学习信号；
- candidate 的上游 test 仍受 flow overlap 和 modality mismatch 污染。

## 4. 对齐方案

### 4.1 保留 Tanwei 自己的承重差异

以下内容比 TrafficLLM 论文更适合产品目标，不应为了“对齐”删除：

- Edge 在 Central 不可用时完成本地闭环；
- SVM 低成本预筛、LLM 只处理有界候选；
- 原始 pcap/payload 不发往 Central 或外部 LLM；
- ModelPrediction 经过契约解析、guardrail、provenance 和失败封闭；
- adapter 默认关闭，ModelPackage 可回滚；
- 检测优先，traffic generation 不进入 MS-01。

### 4.2 建立 Traffic Representation v2

推荐把生产表示拆为三层：

1. **flow header**：L4 protocol、endpoint role/service bucket、packet count、duration、total bytes；不放绝对 IP、MAC、frame number、checksum。
2. **bounded packet sequence**：每包 direction、length、delta-time bucket、payload length、TCP flags、window/header length或 UDP length；最多 N 包，顺序稳定。
3. **protocol extension**：TLS record、DNS、HTTP 等结构化派生字段按 capability 显式加入；默认不放 raw ciphertext、完整 body 或 packet hex。

训练和 runtime 必须调用同一 serializer 真源。截断单位是字段和 packet，不是任意字符尾切。

### 4.3 恢复任务本体，不直接照搬 NLP router

Tanwei API 已经知道自己在执行安全检测，不需要训练 9209 条自然语言 stage1 router。应迁移的是“显式 task/capability boundary”：

- `encrypted-flow-signal`：长度、方向、时序、TCP/UDP/TLS/DoH 结构；
- `http-exploit`：只有 runtime 本地 HTTP parser 成立后才启用；
- 未来任务通过 deterministic capability router 选 adapter，不让 1B 模型自由决定调用哪个安全能力。

更深层的本体问题是 Malware、C2、Exploit 并非互斥类别。推荐未来模型输出 `verdict + signal set`，legacy 单标签只作为确定性兼容投影。该契约变化必须另行确认，不能在本研究中直接实施。

### 4.4 重建数据，而不是继续使用旧 processed_data

推荐数据路径：

```text
上游 train + test packet rows
-> 去除不稳定/敏感字段
-> canonical bidirectional flow key
-> 按 frame time/number 聚成最多 N packet 的 flow
-> capture/session 代理分组
-> 先 split group，再做 label balance / reservoir sample
-> immutable snapshot + manifest
```

约束：

- 若未来取得原始 pcap/capture id，必须替代代理 key；当前镜像只有预处理 JSONL，证据上限受限。
- CSIC 不进入 encrypted-flow snapshot。
- DAPT 在 stage/capture 语义修复前继续隔离。
- APP53 只作为 Normal/hard-negative 与时间漂移轨，不证明攻击 recall。
- 不复用旧 `tanwei-adapter-tran-log/processed_data`；它含错误 DoH 映射、packet-random split、伪造 confidence/rationale 和旧模态。

### 4.5 训练目标与 A10 策略

首个可辩护实验仍使用 MiniCPM5-1B + fresh BF16 LoRA，不改 tokenizer，不做 stage1，不 merge adapter。

训练目标先缩成最小稳定 JSON，例如：

```json
{"label":"C2"}
```

`confidence` 必须来自独立校准；没有 gold rationale/evidence 时不训练模型编造。若后续接受多信号契约，再改为短 `verdict + signals` 输出。

A10 顺序：

1. 本地只重建有界 snapshot、token audit、base forward 和 1-step artifact smoke；
2. A10 先运行 50～100 step pilot，必须同时记录 base-before 与 adapter-after；
3. pilot 验证 eval、checkpoint、强制中断/resume、tokens/s、VRAM、padding 和 deterministic decode；
4. 再做 256→1000→2500 flow/label 的 learning curve，质量无增长即停止，不默认耗尽 2000 万 token；
5. custom tokenizer、packing、LoRA rank 搜索只在表示 v2 已证明后做单变量消融。

### 4.6 评估必须匹配产品分布

至少四层：

1. flow-group in-domain holdout；
2. cross-dataset / temporal holdout；
3. SVM candidate-conditional benchmark，包含 hard negatives；
4. 真实 pcap 端到端事件级 replay，报告 false positives per capture/time，而非只报 packet F1。

同时报告 macro-F1、每信号 recall/precision、PR-AUC、contract-ok、abstention/parse failure、latency、VRAM 和成本。TrafficLLM 发布脚本的 weighted F1 与前 1000 条评估只能作复现对照，不能作晋升门。

### 4.7 Adapter 生命周期

- adapter artifact 与 exact base revision、tokenizer hash、representation schema、task ontology、dataset snapshot 强绑定；
- 更新产生新 challenger，不覆盖旧 adapter；
- registry 支持 insert/update/rollback，但操作由 Tanwei 自己实现和验证；
- base 更新后重新训练或完整资格验证 adapter，不能声称“只换 base，adapter 不动”。

## 5. 明确不迁移

- 不迁移未接入训练链的 TrafficLLM SentencePiece tokenizer；
- 不迁移 9209 条自然语言 stage1 router 到固定 Edge 检测 API；
- 不迁移 raw ciphertext/payload hex 作为默认生产输入；
- 不迁移 packet-random split、20K steps、随机采样检测解码；
- 不迁移 traffic generation 到 MS-01；
- 不把论文 6B/7B 指标外推为 MiniCPM5-1B 预期；
- 不把发布 EA-PEFT 脚本当生产 adapter registry。

## 6. 当前放行门与待确认决策

### 立即生效的研究门

- 暂停 `minicpm5_a10_pilot.json` 和 candidate；
- G0 仍只证明旧 harness 能 backward/save/reload，不证明五字段方案正确；
- 先完成 Representation v2 + bidirectional flow aggregation + group resplit 的 Spec 修订和本地机械验证。

### 已接受架构决策

**R1：接受“先重建 flow-level Representation v2 和 split，再启动 A10 pilot”。**

2026-08-11 用户已接受。后续路径：

1. 修订 MS-01 Development Spec；
2. 实施 runtime/training 共享 serializer 与 packet direction；
3. 合并上游 train/test 后按 canonical flow 重聚合、重切分；
4. 重跑 G0；
5. 再决定单标签兼容 adapter，还是 `verdict + signal set` 的任务本体升级。

R1 已晋升为 D-77，并进入 [MS-01 Development Spec v2](../development/01-edge-model-baseline-v2.md)。本 Research 转 `resolved`；它仍不直接授权产品代码或训练。

## 证据锚点

- [TrafficLLM 完整论文](../../../training/TrafficLLM/docs/TrafficLLM.md)
- [TrafficLLM packet preprocess](../../../training/TrafficLLM/preprocess/packet_data_preprocess.py)
- [TrafficLLM split implementation](../../../training/TrafficLLM/preprocess/preprocess_utils.py)
- [TrafficLLM tokenizer prototype](../../../training/TrafficLLM/tokenization/traffic_tokenizer.py)
- [TrafficLLM dual-stage inference](../../../training/TrafficLLM/inference.py)
- [TrafficLLM EA-PEFT prototype](../../../training/TrafficLLM/EA-PEFT/ea-peft.py)
- [Tanwei dataset adaptation](../../../training/adapter_pipeline/dataset.py)
- [Tanwei dataset preparation](../../../training/adapter_pipeline/scripts/prepare_dataset.py)
- [Tanwei MiniCPM trainer](../../../training/adapter_pipeline/trainer.py)
- [Tanwei Edge flow representation](../../../services/edge-agent/app/flow_processor.py)
