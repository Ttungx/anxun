# 上云全量训练完整指南

本文档回答一个具体问题：当 `local_smoke` 和 `local_small` 都已经通过后，如何把同一条训练链路放到云端执行 `modelscope_full` 全量训练，并保留足够证据支撑上线判断。

先写结论：

- 这不是第一轮验证文档，而是本地放行后的下一步。
- 云端全量训练使用 `model/train/edge_trafficllm_vllm/configs/modelscope_full.json`。
- 云端环境必须按真实训练加载路径直接支持 `qwen3_5`，不能再依赖已经删除的本地临时 `PYTHONPATH` overlay。
- 训练是否值得继续投入，以证据和服务接入结果为准，不以“任务跑起来了”作为放行依据。

## 1. 进入本指南前的前提

只有下面条件同时成立，才进入本 runbook：

- `local_smoke` 已通过，证明链路通。
- `local_small` 已通过，证明趋势不是偶然样本。
- 本地已经完成至少一轮：
  - 数据准备
  - adapter 训练
  - 离线评估
  - `central-edge-model-service` adapter 接入验证
- 本地证据已经留档，满足 [local-training-validation-gate.md](local-training-validation-gate.md) 的要求。

如果上述任一条件不成立，不建议直接切到云端全量训练。

## 2. 本次全量训练到底跑什么

本次云端 profile 是：

- `model/train/edge_trafficllm_vllm/configs/modelscope_full.json`

当前配置含义很直接：

- `profile = modelscope_full`
- `train_per_label = -1`
- `eval_per_label = -1`
- 数据集范围包含：
  - `ustc-tfc-2016`
  - `iscx-botnet-2014`
  - `dohbrw-2020`
  - `csic-2010`
  - `dapt-2020`
  - `app53-2023`

这表示：

- 相比已经放行过的 `local_small`，关键变化不是数据集集合，而是抽样上限从 `train_per_label = 128`、`eval_per_label = 32` 放大为 `-1 / -1`。
- 不再按 `local_smoke` / `local_small` 的固定样本数抽样。
- 只要 `prepare_edge_dataset.py` 能读取到标签映射后的样本，就会把该 profile 中可用样本全部纳入。
- 相比 `local_smoke`，这里额外把 `app53-2023` 也纳入全量训练。

当前第一阶段标签目标仍然是：

- `Malware`
- `Exploit`
- `C2`
- `Suspicious`
- `Normal`

不要把云端全量训练理解成“扩大标签空间”；它只是把已经在本地放行过的同一任务，放到更大的数据规模上执行。

## 3. 依赖前置

### 3.1 必须满足的资产

云端训练环境必须能访问下面资产：

- `model/train/TrafficLLM_Datasets/`
- `model/train/qwen3.5-0.8b/`
- `model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke`
- 当前仓库里的 `model/train/edge_trafficllm_vllm/`
- 当前仓库里的 `model/train/new_tun/`

如果云端挂载路径与本地不同，可以改命令参数，但不要改动训练脚本逻辑。

### 3.2 必须满足的 Python 依赖

最少需要：

- `torch`
- `transformers`
- `peft`
- `datasets`
- `trl`

这里最关键的是 `transformers`。

当前基座模型 `model/train/qwen3.5-0.8b/config.json` 明确声明：

- `model_type = qwen3_5`
- `architectures = ["Qwen3_5ForConditionalGeneration"]`

因此云端镜像必须满足：

- `transformers` 能识别 `qwen3_5`
- `AutoConfig.from_pretrained(..., trust_remote_code=True)` 可成功
- `AutoTokenizer.from_pretrained(..., trust_remote_code=True)` 可成功
- 真实训练入口会先尝试 `AutoModelForImageTextToText.from_pretrained(..., trust_remote_code=True)`，失败后再 fallback 到 `AutoModelForCausalLM.from_pretrained(..., trust_remote_code=True)`，因此至少要有其中一条模型加载路径能成功

不能再依赖已经删除的本地临时 `PYTHONPATH` overlay 去补模型类注册。云端环境必须按真实训练脚本的加载路径直接可用，否则这轮全量训练不应启动。

建议先做一次前置检查：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/check_local_smoke_prereqs.py \
  --dataset-root /root/anxun/model/train/TrafficLLM_Datasets \
  --base-model-path /root/anxun/model/train/qwen3.5-0.8b \
  --stage1-adapter-path /root/anxun/model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke
```

在云端路径不同的情况下，把上面 3 个路径替换成云端实际挂载路径。

如果要把检查补到和真实训练入口更一致，建议再执行一次最小模型加载验证：

```bash
rtk proxy python3 - <<'PY'
from transformers import AutoModelForCausalLM, AutoModelForImageTextToText, AutoTokenizer

model_path = "/root/anxun/model/train/qwen3.5-0.8b"
tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
print("tokenizer ok", tokenizer.__class__.__name__)
try:
    model = AutoModelForImageTextToText.from_pretrained(
        model_path,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    print("image_text_model ok", model.__class__.__name__)
except Exception as exc:
    print("image_text_model fallback", exc.__class__.__name__, str(exc))
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    print("causal_lm ok", model.__class__.__name__)
PY
```

放行标准：

- 所有依赖包可导入
- 数据目录存在
- 基座模型目录存在
- stage1 adapter 目录存在
- base model compatibility 检查通过
- 至少一条真实模型加载路径可成功

### 3.3 建议额外固化的环境信息

训练开始前，建议额外留档：

- `python --version`
- `pip show transformers`
- `pip show peft`
- `pip show trl`
- `nvidia-smi`
- 当前 git commit SHA

重点不是形式，而是后续能准确回答“这轮云端训练到底跑在什么环境上”。

## 4. 数据准备

全量训练前，先独立完成一次 `modelscope_full` 数据准备，不要把数据准备和训练启动混成一步。

建议输出目录：

- `model/train/edge_trafficllm_vllm/data/modelscope_full`

建议命令：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py \
  --plan model/train/edge_trafficllm_vllm/configs/dataset_plan.json \
  --profile model/train/edge_trafficllm_vllm/configs/modelscope_full.json \
  --output-dir model/train/edge_trafficllm_vllm/data/modelscope_full
```

预期产物：

- `train.jsonl`
- `eval.jsonl`
- `manifest.json`

数据准备完成后，至少核对下面几点：

- `manifest.json` 中 `profile` 为 `modelscope_full`
- `train_count` 与 `eval_count` 非零
- 标签分布可解释，没有只剩单类或明显异常偏斜
- 抽查生成的 `train.jsonl` / `eval.jsonl`，确认至少存在带 `source_dataset=app53-2023` 证据的样本
- 没有出现数据文件缺失、空文件、路径错挂载的问题

如果这里已经失败，不要进入训练阶段。

## 5. 训练启动

当前云端入口脚本是：

- `model/train/edge_trafficllm_vllm/scripts/modelscope_train.py`

它本质上会把以下 4 个参数转给 `train_edge_adapter.py`：

- `--prepared-dir`
- `--model-path`
- `--stage1-adapter`
- `--output-dir`

建议先做一次 dry-run，确认命令拼装正确：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir model/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /root/anxun/model/train/qwen3.5-0.8b \
  --stage1-adapter /root/anxun/model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir model/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-full \
  --dry-run
```

确认无误后再启动真实训练：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/modelscope_train.py \
  --prepared-dir model/train/edge_trafficllm_vllm/data/modelscope_full \
  --model-path /root/anxun/model/train/qwen3.5-0.8b \
  --stage1-adapter /root/anxun/model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir model/train/edge_trafficllm_vllm/artifacts/edge-traffic-modelscope-full
```

训练阶段的最低成功标准：

- 任务真实完成，不是只跑了 `--dry-run`
- 输出目录存在
- adapter 核心文件齐全
- 训练日志中没有模型类识别失败、tokenizer 加载失败、数据文件为空、显存 OOM 后静默中断这类问题

如果训练中断，先判因，再决定是重试还是 No-Go，不要直接把半成品当结果继续推进。

## 6. 需要保存的证据

云端全量训练结束后，至少保留下列证据：

- 使用的 profile 文件路径：`modelscope_full.json`
- 数据准备产物目录
- `manifest.json`
- 真实训练启动命令
- dry-run 输出命令
- 训练开始时间、结束时间、任务状态
- 训练日志
- adapter 输出目录名
- adapter 目录核心文件清单
- 当前 git commit SHA
- 云端镜像或环境版本信息

如果后面还要做评估和服务接入，则继续追加：

- 离线评估报告
- 服务 env 片段
- 服务启动日志
- 至少一条真实请求/响应样例

没有这些证据，就很难区分“训练结果不好”与“环境本身就不对”。

## 7. 服务侧接入验证

训练产物出来以后，不要只看 adapter 目录存在，还要验证服务侧能真正接住。

### 7.1 生成服务 env

先渲染 adapter 环境变量：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/render_service_env.py \
  --adapter-name edge-traffic-modelscope-full \
  --adapter-path /models/adapter/edge-traffic-modelscope-full
```

预期至少包含：

- `ENABLE_ADAPTERS=true`
- `DEFAULT_ADAPTER=edge-traffic-modelscope-full`
- `DEFAULT_ADAPTER_PATH=/models/adapter/edge-traffic-modelscope-full`
- `VLLM_MAX_LORA_RANK=32`

### 7.2 启动后的最低验证

服务接入最少要证明三件事：

1. `central-edge-model-service` 能启动
2. 默认 adapter 已被正确挂载
3. 返回内容满足 `edge-agent` contract

建议保留：

- 服务启动日志
- adapter 加载日志
- 一条真实分类请求
- 对应响应 JSON

最低检查项：

- 返回包含 `label`
- 返回包含 `confidence`
- 返回包含 `rationale`
- 返回包含 `evidence_signals`
- 返回 JSON 可被现有服务链路解析

### 7.3 建议的离线服务验证

如果云端或回传环境能访问模型服务，可直接复用当前评估脚本：

```bash
rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py \
  --eval-file model/train/edge_trafficllm_vllm/data/modelscope_full/eval.jsonl \
  --base-url http://127.0.0.1:8090 \
  --model edge-traffic-modelscope-full \
  --report-file model/train/edge_trafficllm_vllm/reports/modelscope_full_edge-traffic-modelscope-full.json
```

这个脚本当前会复用运行时的：

- `TrafficTokenizer.parse_llm_response`
- `GuardrailPolicy.from_env()`
- `classification_guardrails.apply_guardrails`

因此它比只看训练日志更接近真实服务接入结果。

## 8. Go / No-Go

### Go

只有下面条件同时成立，才建议把这轮云端全量训练判为可继续推进：

- `modelscope_full` 数据准备成功
- 云端训练真实产出 adapter
- 至少一条真实训练模型加载路径能成功识别并加载 `qwen3_5`
- 训练日志无关键错误
- 评估结果可解释，且没有明显反向退化
- `central-edge-model-service` 成功接入 adapter
- 返回满足 `edge-agent` contract 的 JSON
- 证据留档完整

### No-Go

出现任意一种情况，都建议暂停并回到环境或本地链路修正：

- 仍然需要临时 `PYTHONPATH` overlay 才能识别 `qwen3_5`
- `prepare_edge_dataset.py` 生成空数据或异常分布
- 训练没有产出完整 adapter
- 服务能启动，但默认 adapter 没有真正生效
- 响应不满足 contract
- 结果退化明显，但缺少足够证据定位原因

## 9. 推荐执行顺序

建议严格按下面顺序执行：

1. 确认 `local_smoke` 和 `local_small` 已放行
2. 做云端依赖与模型兼容性检查
3. 独立完成 `modelscope_full` 数据准备
4. 先 dry-run，再启动真实训练
5. 保留训练与环境证据
6. 用训练产物做服务接入验证
7. 基于证据做 Go / No-Go

一句话总结：

`modelscope_full` 不是“去云上碰碰运气”，而是把已经在本地证明过的链路，用完整依赖、完整数据和完整证据再执行一遍，并最终回答“这份 adapter 能不能真的进入服务侧验证”。
