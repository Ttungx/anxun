# TrafficLLM 论文与数据参考

本文档只回答一个问题：TrafficLLM 的哪些思想和哪些数据，值得迁移到本项目；哪些只能参考而不应照搬。

## 1. 论文中的三条核心主线

根据 [TrafficLLM论文.md](../TrafficLLM论文.md)，TrafficLLM 的核心不是“某个具体脚本”，而是三条设计主线：

### 1.1 Traffic-domain tokenization

TrafficLLM 认为网络流量与自然语言之间存在 modality gap，因此需要专门的流量表示与 tokenization 方式，来缩短 token 长度并保留流量结构信息。

对本项目的启发：

- 我们不必照搬论文里的全部 tokenizer 研究过程
- 但训练输入应保持结构化、稳定、可复用，避免把线上拿不到的字段塞进训练样本

### 1.2 Dual-stage tuning pipeline

TrafficLLM 先做 instruction tuning，再做 task-specific traffic learning：

- stage1: 让模型理解安全专家的任务描述文本
- stage2: 让模型学习具体流量模式

对本项目的启发：

- `new_tun` 沿用了这一路线，因此是最直接的代码参考
- 但本项目未必需要“一个 stage1 + 多个 task-specific adapter”作为最终线上形态
- 更合理的方向更可能是：保留 dual-stage 思路，但让第二阶段收敛到“面向本项目统一标签空间”的 adapter

### 1.3 EA-PEFT

论文强调用 PEFT 把能力拆成可扩展 adapter，以降低在新环境下的再训练成本。

对本项目的启发：

- 这与当前 `vLLM + 原始权重 + adapter` 的部署方向完全一致
- 因此“保留基座 + 增量 adapter”的大方向应继续采用
- 但论文原始 EA-PEFT 是多任务、多 adapter 的研究框架，本项目需要的是面向单一分类契约的工程化收敛版本

## 2. 论文实验对当前项目真正有价值的部分

论文中对本项目最有价值的，不是全部 benchmark 数字，而是下面这些结论：

- TrafficLLM 在 10 个场景、229 类流量上验证了跨任务泛化能力
- dual-stage tuning 明显优于直接一步微调
- EA-PEFT 显著降低了新场景适配成本
- APT 与 concept drift 这类“未见分布变化”场景，是论文特别强调的泛化价值点

对本项目而言，这意味着：

- 我们可以合理复用 TrafficLLM 的训练思想，而不是只把它当作某个单任务分类器
- 但在工程目标上，仍然应优先服务本项目现有的边缘分类标签契约，而不是追求复刻论文全部任务面

## 3. 数据集怎么理解

### 3.1 instruction 数据

`TrafficLLM_Datasets/instructions/instruction.json` 当前约 9209 条，用于 stage1。

从样本可见，记录格式是：

- `instruction`
- `output`

这与 `new_tun/train/train_qwen_lora.py` 已支持的数据格式完全兼容。

### 3.2 stage2 数据

各任务数据文件样本也普遍是：

- `instruction`
- `output`

部分文件为 JSONL 风格，这一点非常关键，因为后续新的数据准备脚本必须兼容它。

## 4. 各任务对本项目的参考价值

下表是“从论文任务到本项目”的工作视角，不是最终标签映射结论：

| task code | 原任务 | 对本项目价值 | 当前判断 |
| --- | --- | --- | --- |
| `MTD` | Malware Traffic Detection | 直接相关 | 必看 |
| `BND` | Botnet Detection | 直接相关 | 必看 |
| `WAD` | Web Attack Detection | 直接相关 | 必看 |
| `AAD` | APT Attack Detection | 直接相关 | 必看 |
| `MDD` | Malicious DoH Detection | 相关 | 高优先级参考 |
| `CD` | Concept Drift Analysis | 泛化/鲁棒性参考 | 高优先级参考 |
| `EVD` | Encrypted VPN Detection | 更偏流量识别任务 | 可选参考 |
| `TBD` | Tor Behavior Detection | 更偏流量识别任务 | 可选参考 |
| `EAC` | Encrypted App Classification | 更偏应用识别任务 | 可选参考 |
| `WF` | Website Fingerprinting | 更偏网站识别任务 | 可选参考 |

## 5. 不应直接照搬的部分

### 5.1 不应直接照搬“多任务线上路由”

`new_tun` 当前的思路更接近：

- 先做 stage1 adapter
- 再做多个 stage2 task-specific adapter
- 通过 registry/router 做任务路由

这更像论文复现或实验平台，不像本项目线上统一分类服务。

### 5.2 不应直接照搬论文的标签体系

TrafficLLM 不同数据集的原始标签空间差异很大：

- 有的是恶意软件家族名
- 有的是 botnet 家族名
- 有的是 `benign/malicious`
- 有的是 App 名、网站名、VPN 类型、Tor 行为

本项目后续必须做的是：

- 基于这些数据重新建立“本项目统一标签空间”
- 再决定哪些数据集直接进入主训练集，哪些只用于辅助、验证或不纳入第一版

### 5.3 不应把论文中的全部研究目标都变成第一版工程目标

论文覆盖：

- detection
- generation
- unseen data
- real-world evaluation
- 多基座对比

但本项目第一版工程目标应当更聚焦：

- 针对当前边缘分类契约训练可部署 adapter
- 本地 smoke 可跑
- 测试集验证可解释
- 能够接入 `central-edge-model-service`

## 6. 对后续实施最重要的论文式结论

如果只保留最关键的实施启发，可以压缩为四条：

- 保留 dual-stage 思想，但最终产物要服务本项目统一分类契约
- 保留 PEFT / adapter 思想，不再走 GGUF 量化链路
- 原始数据集是宝贵语料，但不能不经标签归一就直接混训
- 应优先复用现成训练核心，少重写，多把精力花在数据映射、评估和接入契约上
