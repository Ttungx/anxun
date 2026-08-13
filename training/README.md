# 模型训练工作区

本目录只服务探微 Edge 任务模型。当前基座固定为 `MiniCPM5-1B`，首个产物是 USTC `encrypted-malware-traffic/v1` 独立 adapter；不 merge、不量化、不生成 GGUF。

## 执行边界

- 本地：RTX 4060 Laptop 8GB，只做数据、模板、基座前向和最多 2 个 optimizer step 的受控烟雾验证。它证明训练链可运行，不证明模型质量。
- 云端：ModelScope Notebook，单卡 A10 24GB，Ubuntu 22.04、CUDA 12.8.1、Python 3.12、PyTorch 2.10.0。pilot 通过后才运行 candidate。
- adapter：始终独立保存；部署时加载精确基座快照和 adapter，不因模型更新覆盖历史产物。
- 顺序：USTC malware adapter 独立验收后，才分别考虑 Botnet、DoH；TrafficLLM 全任务训练不是当前完成条件。

## 目录职责

| 路径 | 角色 | 规则 |
| --- | --- | --- |
| `adapter_pipeline/` | 当前数据准备、训练、评估代码 | 唯一可执行训练实现 |
| `MiniCPM5-1B/` | 本地基座快照 | 大文件，不提交 Git |
| `trafficllm_raw_data/` | TrafficLLM 原始数据镜像 | 只读；由流式、有界 profile 读取 |
| `TrafficLLM/` | 上游研究仓库 | 只作参考，不进入运行路径 |
| `tanwei-adapter-tran-log/` | 旧训练数据与日志 | 历史证据，不是新数据真源 |
| `archive/` | 旧 Qwen 训练代码证据 | 不得导入或执行 |

生成物统一写入 `adapter_pipeline/data/`、`artifacts/`、`reports/`，除 `.gitkeep` 外不提交。唯一例外是冻结的 `data/ustc_e0_local/` snapshot：它是训练输入资产，提交进 Git 以便云端 `git clone` 直接消费；再生成新档位时按相同方式冻结并提交。

当前入口和精确命令见 `adapter_pipeline/README.md`。训练决策与验收门见 `docs/exec-plans/development/01-edge-model-baseline-v2.md`。
