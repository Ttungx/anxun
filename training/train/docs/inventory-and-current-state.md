# training/train 资产清单与当前状态

本文档用于回答三个问题：

1. `training/train` 里现在到底有哪些可用资产
2. 哪些是后续工作应该反复引用的真源
3. 哪些内容已经过时、缺失，或者只能作为本地实验留档

## 1. 资产总览

| 路径 | 类型 | 说明 | 后续用途判断 |
| --- | --- | --- | --- |
| `2026-04-09-trafficllm-qwen-edge-gguf-design.md` | 设计文档 | 旧链路，目标是 GGUF 与量化交付 | 只保留背景价值 |
| `TrafficLLM论文.md` | 论文整理 | TrafficLLM 的核心思想、实验与任务背景 | 方法论真源 |
| `TrafficLLM_Datasets/` | 数据集 | 10 类任务数据与 instruction 数据 | 数据真源 |
| `images/` | 图像 | 论文配图与说明图 | 仅辅助理解 |
| `new_tun/` | 代码 | 队友整理好的双阶段 Qwen LoRA 训练工作区 | 当前最重要的代码真源 |
| `qwen3.5-0.8b/` | 模型 | 本地基座模型 | 训练与部署基座 |
| `qwen3.5-0.8B-traffic_adapter/` | 模型产物 | 既有 ModelScope adapter 产物 | 现有实验对照资产 |
| `edge_trafficllm_vllm/` | 训练工作区 | 面向本项目新方案的本地训练、评估、接入包装目录 | 当前已成形，但放行标准仍需按本地验证门执行 |
| `docs/` | 文档 | 当前补充的参考文档 | 后续索引入口 |

## 2. 当前最值得复用的代码真源

### 2.1 `new_tun/`

`new_tun/` 是当前目录下唯一完整成形的训练代码工作区。

重点文件如下：

| 路径 | 作用 | 说明 |
| --- | --- | --- |
| `new_tun/train/train_qwen_lora.py` | LoRA 训练主入口 | 支持 `instruction/output`、`messages`、resume checkpoint、LoRA 注入、bf16/fp16 自动选择 |
| `new_tun/train/run_stage1.py` | 第一阶段包装器 | 调 `train_qwen_lora.py` 做 instruction tuning |
| `new_tun/train/run_stage2_task.py` | 第二阶段单任务包装器 | 基于 stage1 adapter 继续做单任务训练 |
| `new_tun/train/run_stage2_all.py` | 第二阶段多任务循环入口 | 批量跑所有 stage2 任务 |
| `new_tun/train/build_registry.py` | adapter 注册表生成 | 为推理侧构建 adapter registry |
| `new_tun/modelscope/modelscope_train.py` | ModelScope 启动器 | 适配云端训练环境 |
| `new_tun/config/tasks.json` | 任务元数据 | 定义 NLP 与 10 个 stage2 task |
| `new_tun/config/output_schema.json` | 输出 schema | 当前 `new_tun` 推理示例输出格式 |
| `new_tun/utils/task_config.py` | 任务配置解析 | 将任务路径解析为绝对路径 |
| `new_tun/utils/registry.py` | registry 读写 | 管理 adapter_set 与 default_adapter |

### 2.2 `new_tun` 的关键能力判断

- 训练核心可直接复用。
- 任务拆分方式可作为参考，但未必需要 1:1 沿用到本项目。
- 推理侧 `infer/` 仅是 task router 示例，不是本项目的线上接入实现。
- 当前 `output_schema.json` 与本项目 `edge-agent` 分类契约不一致，后续必须重做或适配。

## 3. 数据集清单

### 3.1 格式说明

`TrafficLLM_Datasets/` 下很多文件虽然以 `.json` 命名，但实际并不是单个 JSON 数组，而是：

- JSONL
- 或多行逐条 JSON 对象
- 或单个 JSON 对象字典

因此后续任何数据准备脚本，都必须用“兼容 JSON array + JSONL + 单对象”的读取逻辑，不能只写死一种格式。

### 3.2 数据量概览

以下统计来自本地现有数据：

| 数据集 | 任务方向 | train | test | 标签数 | 备注 |
| --- | --- | ---: | ---: | ---: | --- |
| `instructions` | stage1 instruction tuning | 9209 | - | - | 专家指令与改写指令 |
| `ustc-tfc-2016` | MTD | 48282 | 2537 | 20 | 恶意软件流量与正常应用混合 |
| `iscx-botnet-2014` | BND | 23750 | 1250 | 5 | `IRC/normal/Virut/Neris/RBot` |
| `dohbrw-2020` | MDD | 47500 | 2500 | 2 | `benign/malicious` |
| `csic-2010` | WAD | 25953 | 8651 | 2 | Web 攻击检测 |
| `dapt-2020` | AAD | 9500 | 500 | 2 | `APT/normal` |
| `iscx-vpn-2016` | EVD | 61609 | 3242 | 14 | VPN 加密流量分类 |
| `iscx-tor-2016` | TBD | 38000 | 2000 | 8 | Tor 行为分类 |
| `cstnet-2023` | EAC | 92822 | 4885 | 20 | 加密 App 分类 |
| `cw100-2018-2024` | WF | 60400 | 3000 | 163 | 目录里同时含 2018 与 2024 两代数据 |
| `app53-2023` | CD | 102600 | 5400 | 54 | 概念漂移 / App 漂移分析 |

### 3.3 与 `new_tun` 的任务绑定

`new_tun/config/tasks.json` 当前定义如下：

| task code | task name | 数据集 |
| --- | --- | --- |
| `NLP` | Traffic Instruction Tuning | `instructions/instruction.json` |
| `MTD` | Malware Traffic Detection | `ustc-tfc-2016` |
| `BND` | Botnet Detection | `iscx-botnet-2014` |
| `MDD` | Malicious DoH Detection | `dohbrw-2020` |
| `WAD` | Web Attack Detection | `csic-2010` |
| `AAD` | APT Attack Detection | `dapt-2020` |
| `EVD` | Encrypted VPN Detection | `iscx-vpn-2016` |
| `TBD` | Tor Behavior Detection | `iscx-tor-2016` |
| `EAC` | Encrypted App Classification | `cstnet-2023` |
| `WF` | Website Fingerprinting | `cw100-2024` |
| `CD` | Concept Drift Analysis | `app53-2023` |

## 4. 已有模型与 adapter 资产

### 4.1 基座模型

`qwen3.5-0.8b/` 是当前本地基座模型目录。根据其 README：

- 基座为 `Qwen/Qwen3.5-0.8B-Base`
- 为 Transformers / vLLM / SGLang 等格式兼容权重
- 当前部署方向与 `vLLM + HuggingFace 权重` 是一致的

### 4.2 已有 adapter 目录

`qwen3.5-0.8B-traffic_adapter/` 下当前可见 12 个 adapter 目录：

- `qwen3.5-traffic-instruction-smoke`
- `qwen3.5-traffic-instruction-real`
- `qwen3.5-mtd`
- `qwen3.5-bnd`
- `qwen3.5-mdd`
- `qwen3.5-wad`
- `qwen3.5-aad`
- `qwen3.5-evd`
- `qwen3.5-tbd`
- `qwen3.5-eac`
- `qwen3.5-wf`
- `qwen3.5-cd`

从 adapter config 可见，这批产物大体使用：

- `peft_type = LORA`
- `r = 16`
- `lora_alpha = 32`
- `lora_dropout = 0.05`
- 目标模块包含 `q_proj/k_proj/v_proj/o_proj/up_proj/down_proj/gate_proj` 等

这说明当前目录里已经有一批可用于：

- 观察训练产物目录结构
- 对比 task-specific adapter 命名方式
- 确认 LoRA 参数设置基线

但它们仍然是“TrafficLLM 风格多任务 adapter 资产”，不是已经适配本项目标签契约的最终产物。

## 5. 当前不完整或需要警惕的部分

### 5.1 `edge_trafficllm_vllm/`

当前这个目录已经有完整的第一阶段本地工作区骨架，包括：

- `configs/`
- `scripts/`
- `dataset_utils.py`
- `evaluation_utils.py`
- `README.md`
- `artifacts/.gitkeep`
- `data/.gitkeep`
- `reports/.gitkeep`

这意味着它已经不是“只有 pyc 的残留目录”，而是：

- 当前本项目训练适配工作的受控落点
- 本地 smoke 训练与评估的第一入口
- 衔接 `new_tun` 训练核心与本项目运行时契约的包装层

但它的当前限制也要明确：

- 它解决的是“本地闭环与云端前置验证”，还不是最终的云端交付凭证
- `evaluate_edge_adapter.py` 现在已经复用了 `edge-agent` 侧的 runtime parser、guardrail policy 和 `max_tokens=96` 约束；当前剩余限制主要在于部分 `eval.jsonl` 样本只有串好的 instruction 文本，无法 100% 还原 runtime 输入形态
- 是否可以进入云端全量训练，应以 [local-training-validation-gate.md](local-training-validation-gate.md) 为准，而不是以“目录看起来完整”来判断

### 5.2 旧 GGUF 设计文档

`2026-04-09-trafficllm-qwen-edge-gguf-design.md` 的价值主要在于：

- 它记录了早期对标签归一、数据抽样、训练资产目录化的思考
- 它能帮助识别哪些问题当时已经考虑过

但它的核心假设已经与现在不一致：

- 旧目标：`llama.cpp + GGUF + Q4_K_M`
- 当前目标：`vLLM + 原始权重 + adapter`

所以它只能当历史背景，不能当当前实施方案。

## 6. Git 与协作状态提醒

当前 `.gitignore` 中存在 `model/*` 规则，因此：

- `training/train` 下的大多数内容属于本地训练资产，不会默认进入版本控制
- 本目录下补的 README 与 docs 也是本地参考文档

这对于后续工作意味着两件事：

- 这里很适合放大模型、数据集、adapter、临时训练输出
- 如果后续某些脚本或文档需要长期协作维护，就应考虑迁移到受版本控制的路径，或单独放开 ignore 规则

## 7. 后续查阅优先级

建议后续工作默认按以下顺序查阅：

1. `new_tun/train/train_qwen_lora.py`
2. `edge_trafficllm_vllm/`
3. `new_tun/config/tasks.json`
4. `TrafficLLM论文.md`
5. `TrafficLLM_Datasets/`
6. `qwen3.5-0.8B-traffic_adapter/`
7. 旧 GGUF 文档
