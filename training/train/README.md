# training/train

本目录是当前项目的训练与训练参考工作区，用于把 TrafficLLM 的论文、数据集、现有训练脚本、基座模型、已有 adapter 产物，以及后续面向本项目的训练适配工作收拢到一处。

## 当前目标

当前训练目标已经从旧的 `LoRA -> merge -> GGUF -> Q4_K_M -> llama.cpp` 路线切换为：

- 基座模型：`Qwen3.5-0.8B`
- 训练方式：`LoRA / PEFT`
- 部署方式：`vLLM + 原始权重 + adapter`
- 接入位置：`central-edge-model-service`
- 上游调用方：`edge-agent`

这意味着本目录中凡是围绕 GGUF、量化、`llama.cpp` 的设计，只能作为历史背景，不再是当前交付链路的真源。

## 建议阅读顺序

1. [docs/inventory-and-current-state.md](docs/inventory-and-current-state.md)
2. [docs/trafficllm-reference.md](docs/trafficllm-reference.md)
3. [docs/project-adaptation-reference.md](docs/project-adaptation-reference.md)
4. [docs/local-training-validation-gate.md](docs/local-training-validation-gate.md)
5. [docs/cloud-full-training-runbook.md](docs/cloud-full-training-runbook.md)

## 目录现状

| 路径 | 作用 | 当前判断 |
| --- | --- | --- |
| [2026-04-09-trafficllm-qwen-edge-gguf-design.md](2026-04-09-trafficllm-qwen-edge-gguf-design.md) | 旧训练设计 | 仅作历史参考，核心假设已过时 |
| [TrafficLLM论文.md](TrafficLLM论文.md) | TrafficLLM 论文整理稿 | 当前方法论真源 |
| `TrafficLLM_Datasets/` | TrafficLLM 原始数据集 | 当前数据真源 |
| `images/` | 论文配图 | 辅助理解，不是训练真源 |
| [new_tun/](new_tun/) | 队友已有双阶段训练脚本 | 当前最完整、最可复用的代码真源 |
| `qwen3.5-0.8b/` | 本地 Qwen3.5-0.8B 基座模型 | 当前部署与训练基座 |
| `qwen3.5-0.8B-traffic_adapter/` | 已有 ModelScope 训练产物 | 现有 adapter 资产，可用于对照 |
| `edge_trafficllm_vllm/` | 本项目当前本地训练工作区 | 已有脚本、配置、README 和测试，可作为当前训练真源之一 |
| `docs/` | 本次补充的参考文档 | 后续工作索引入口 |

## 已确认的关键结论

- `new_tun/train/train_qwen_lora.py` 是当前最值得复用的训练核心。它已经支持 `instruction/output` 和 `messages` 两种数据格式、LoRA 训练、checkpoint 恢复、bf16/fp16 自动选择。
- `TrafficLLM_Datasets/` 下很多文件虽然扩展名是 `.json`，但实际存储格式是 JSONL 或“多行 JSON 对象”，不能假定为单个 JSON 数组。
- `new_tun/config/tasks.json` 保留了 TrafficLLM 原始任务拆分方式：`NLP + 10 个 stage2 task`，这对后续做“复用哪些任务、舍弃哪些任务、如何映射到本项目标签空间”很重要。
- `qwen3.5-0.8B-traffic_adapter/` 里已经存在 12 个 adapter 目录，包括 stage1 的 smoke/real 产物，以及多个 stage2 任务 adapter，可以作为已有实验资产，不应忽略。
- `edge_trafficllm_vllm/` 现在已经有可维护的脚本、配置和 README，可以承担“本地数据准备 -> 训练包装 -> 评估包装 -> 服务 env 渲染”的第一阶段工作。
- 但“本地是否可以放行到云端全量训练”的标准，不应只看脚本存在或单测通过，而应以 [docs/local-training-validation-gate.md](docs/local-training-validation-gate.md) 为准。
- `training/train` 整体受 `.gitignore` 中的 `model/*` 规则影响，当前更多是“本地训练资产区”而不是“默认会进入版本控制的源码区”。如果后续希望长期协作维护，需要额外考虑哪些文档和脚本应该迁回受版本控制的路径。

## 后续工作中的真源优先级

建议默认按下面顺序取信：

1. 本项目运行时契约：`edge-agent` 与 `central-edge-model-service`
2. 本目录下的 [project-adaptation-reference.md](docs/project-adaptation-reference.md)
3. 本目录下的 [local-training-validation-gate.md](docs/local-training-validation-gate.md)
4. `new_tun/` 中的训练脚本与配置
5. `TrafficLLM论文.md` 与 `TrafficLLM_Datasets/`
6. 旧 GGUF 设计文档

## 当前执行建议

- 第一阶段先锁定 5 类训练目标：`Malware`、`Exploit`、`C2`、`Suspicious`、`Normal`。
- `Scan` 与 `DDoS` 暂不作为第一阶段本地放行门的一部分，因为当前映射数据里还没有为它们准备稳定训练样本。
- 本地验证通过的含义，不是“脚本能跑”，而是“能产出 adapter、能在测试集跑出报告、能被 `central-edge-model-service` 正常加载，并返回符合 contract 的 JSON”。
- 云端全量训练应建立在本地放行门已通过的前提上，而不是把云端当成第一轮问题发现环境。

## 备注

- 本 README 重点回答“这个目录里现在有什么、哪些值得信、后续从哪里继续”，不直接代替实施方案。
- 下一轮真正开始写新训练仓库或改服务接入时，应优先复用 `new_tun` 的训练核心，而不是从零重写训练主逻辑。
