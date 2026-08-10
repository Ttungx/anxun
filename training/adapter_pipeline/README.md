# MiniCPM5 adapter pipeline

当前目录是唯一受维护的 Edge adapter 工作区。它只保留已被项目契约使用、且不依赖旧 Qwen 双阶段假设的代码。

## 已保留

- `dataset.py`：读取 TrafficLLM JSON/JSONL、标签映射、运行时元数据提取。
- `scripts/prepare_dataset.py`：按有界 profile 生成 train/eval JSONL 和 manifest。
- `evaluation.py`、`scripts/evaluate_adapter.py`：复用 Edge runtime parser/guardrail 的离线评估。
- `scripts/render_service_env.py`：生成静态 LoRA 服务配置片段。

## 有意缺失

本目录暂时没有训练入口。旧实现强制 stage1 adapter、绑定 Qwen/多模态 loader，并使用不满足 MiniCPM5 gate 的截断和模板路径。保留它会制造“命令可运行即方案有效”的假象。

后续训练实施必须先完成：

1. canonical serializer 与 assistant-only loss 对齐；
2. 数据去重、隔离切分、token 长度和标签覆盖审计；
3. 本地无 optimizer preflight；
4. A10 小规模 pilot 及 wall-clock/显存/吞吐证据；
5. pilot 放行后才建立 candidate profile 与正式 ModelScope runbook。

`configs/local_preflight.json` 仅用于小样本数据管线检查，不代表训练超参数。`configs/trafficllm_sources.json` 当前仍是待审计的标签映射输入，不是最终数据真源。
