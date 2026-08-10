# 模型训练工作区

本目录只服务探微 Edge 流量分类模型。当前基座固定为 `MiniCPM5-1B`，目标产物是可独立装载、可版本化、可回滚的 LoRA adapter。

## 当前边界

- 本地：数据格式、序列化、配置、dry-run、基座推理和静态检查；禁止 optimizer step。
- 云端：ModelScope Notebook，单卡 A10 24GB，Ubuntu 22.04、CUDA 12.8.1、Python 3.12、PyTorch 2.10.0。
- 部署：本机直接加载 BF16 `MiniCPM5-1B` + 独立 adapter；当前不量化、不 merge、不生成 GGUF。
- 本轮状态：只完成目录和旧代码治理，尚无可执行的 MiniCPM5 trainer；不得把历史 Qwen 脚本当成当前训练入口。

## 目录职责

| 路径 | 角色 | 规则 |
| --- | --- | --- |
| `adapter_pipeline/` | 当前受版本控制的数据准备、评估和运行时辅助代码 | 只允许一套当前实现 |
| `MiniCPM5-1B/` | 本地基座模型快照 | 大文件，不提交 Git，不在普通测试中读取权重 |
| `trafficllm_raw_data/` | TrafficLLM 原始数据镜像 | 只读；全量扫描必须有明确任务 |
| `TrafficLLM/` | 上游研究仓库 | 独立 Git 仓库，只作参考，不在此处修改 |
| `tanwei-adapter-tran-log/` | 旧全量训练数据与日志 | 历史证据，不作为新数据真源 |
| `qwen3.5-0.8b/`、`adapter-qwen3.5-0.8B/` | 旧基座与 adapter | 仅供对照，禁止进入当前训练链 |
| `archive/` | 少量必须保留的旧代码证据 | 不可执行，不可被当前代码导入 |

生成物统一写入 `adapter_pipeline/data/`、`artifacts/`、`reports/`，目录中除 `.gitkeep` 外均被 Git 忽略。

## 当前入口

- 数据记录与标签映射：`adapter_pipeline/dataset.py`
- 小样本数据准备：`adapter_pipeline/scripts/prepare_dataset.py`
- 在线服务契约评估：`adapter_pipeline/scripts/evaluate_adapter.py`
- adapter 服务环境渲染：`adapter_pipeline/scripts/render_service_env.py`
- 当前实现边界：`adapter_pipeline/README.md`
- MS-01 研究与实施约束：`docs/exec-plans/research/01-edge-model-baseline.md`、`docs/exec-plans/development/01-edge-model-baseline.md`

下一阶段先重做训练数据审计、canonical serializer 和本地无训练 preflight；验证通过后，才增加 A10 pilot/candidate trainer 与云端 runbook。
