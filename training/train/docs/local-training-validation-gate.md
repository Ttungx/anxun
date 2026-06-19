# 本地训练验证放行门

本文档定义一个问题：在把训练任务放到 ModelScope 云端做全量训练之前，本地到底要满足哪些“必须过”的条件。

结论先写在前面：

- 本地验证不是为了追求最终最好指标，而是为了证明训练链路、评估链路、服务接入链路都已经打通。
- 第一阶段本地放行范围先锁定为 5 类：`Malware`、`Exploit`、`C2`、`Suspicious`、`Normal`。
- 只有本地放行门通过，才建议进入云端 `modelscope_full` 全量训练。

## 1. 当前阶段的边界

### 1.1 第一阶段标签范围

当前 `training/train/edge_trafficllm_vllm/configs/dataset_plan.json` 已经映射出的训练标签，实际只有：

- `Malware`
- `Exploit`
- `C2`
- `Suspicious`
- `Normal`

因此当前阶段应明确：

- 本地放行门按 5 类判定
- `Scan` 与 `DDoS` 仍保留在线上 contract 白名单中
- 但它们暂不进入第一阶段“训练成功 / 评估通过”的硬门槛

如果后续要把 `Scan` 和 `DDoS` 纳入第一阶段，前提不是改文档，而是先补充稳定的数据来源与映射策略。

### 1.2 本地验证的真正目标

本地验证要回答的不是“脚本写没写完”，而是下面四件事：

1. 能否从真实 TrafficLLM 数据集准备出本项目可用的 train/eval 数据。
2. 能否在本地环境真实产出 adapter。
3. 能否在测试集上得到一份可解释、可对比的评估结果。
4. 能否让 `central-edge-model-service` 成功加载 adapter，并返回符合 `edge-agent` contract 的 JSON。

## 2. 当前仓库里的本地验证链路

当前本地训练工作区在：

- `training/train/edge_trafficllm_vllm/`

第一阶段核心入口：

- 数据准备：`scripts/prepare_edge_dataset.py`
- 训练包装：`scripts/train_edge_adapter.py`
- 评估包装：`scripts/evaluate_edge_adapter.py`
- 云端包装：`scripts/modelscope_train.py`
- 服务 env 生成：`scripts/render_service_env.py`

训练底座来自：

- `training/train/new_tun/train/train_qwen_lora.py`

运行时契约真源来自：

- `services/edge-agent/app/classification_contract.py`
- `services/edge-agent/app/traffic_tokenizer.py`
- `services/edge-agent/app/classification_guardrails.py`
- `services/central-edge-model-service/app/main.py`

## 3. 本地放行门 Checklist

以下 5 个门，缺 1 个都不建议进入云端全量训练。

### 3.1 数据准备门

必须完成：

- 使用 `local_smoke.json` 真实运行一次数据准备脚本。
- 成功生成：
  - `train.jsonl`
  - `eval.jsonl`
  - `manifest.json`
- `manifest.json` 中的 `profile`、`train_count`、`eval_count` 与标签分布可解释。

建议命令：

```bash
rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py \
  --plan training/train/edge_trafficllm_vllm/configs/dataset_plan.json \
  --profile training/train/edge_trafficllm_vllm/configs/local_smoke.json \
  --output-dir training/train/edge_trafficllm_vllm/data/local_smoke
```

放行标准：

- 能读到真实 `TrafficLLM_Datasets`
- train/eval 文件非空
- 抽样后的标签分布符合预期
- 不存在 train/test 文件路径错误或空数据集问题

### 3.2 训练产物门

必须完成：

- 在具备 `torch`、`transformers`、`peft`、`datasets`、`trl` 的本地训练环境中，真实运行一次 `local_smoke` 训练。
- 成功生成 adapter 输出目录，而不是只做 `--dry-run`。

建议命令：

```bash
rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py \
  --model-path /root/anxun/training/train/qwen3.5-0.8b \
  --train-file training/train/edge_trafficllm_vllm/data/local_smoke/train.jsonl \
  --validation-file training/train/edge_trafficllm_vllm/data/local_smoke/eval.jsonl \
  --stage1-adapter /root/anxun/training/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke \
  --output-dir training/train/edge_trafficllm_vllm/artifacts/edge-traffic-v1
```

放行标准：

- 训练过程正常结束
- 输出目录存在
- 目录中至少能看到 LoRA adapter 所需核心文件
- 没有把“仅能 dry-run”误判为训练成功

### 3.3 离线评估门

必须完成：

- 评估必须建立在真实 `eval.jsonl` 上。
- 必须保留 `base` 与 `adapter` 两组对比结果。
- 评估结论必须服务于本项目运行时 contract，而不是只服务于训练脚本内部格式。

当前特别提醒：

- 现有 `scripts/evaluate_edge_adapter.py` 已经复用了 `edge-agent` 线上 parser、guardrail policy 和 runtime-aligned `max_tokens=96` 约束。
- 当前剩余限制不是 parser / guardrail 偏离，而是部分 `eval.jsonl` 样本缺少完整的 `five_tuple / flow_text / flow` metadata，评估器只能在这些样本上回退到训练记录文本，而不能 100% 复刻 runtime 输入。

因此本阶段建议把离线评估门分成两层：

- 工程层：用当前脚本拿到基础对比结果，并确认 contract 解析与 guardrail 行为已经对齐
- 放行层：在默认数据构造链稳定产出足够 runtime metadata 前，不把它当最终唯一依据

最终放行标准应是：

- 能输出结构化评估报告
- 能看到 `base` 与 `adapter` 的对比
- adapter 指标不劣于 base
- 恶意类召回没有出现明显反向退化
- contract 合规性检查与线上真实链路一致

### 3.4 服务接入门

必须完成：

- 用真实 adapter 启动 `central-edge-model-service`
- 让服务在开启 adapter 模式下返回可用结果
- 至少完成 1 次真实请求验证返回 JSON contract

辅助命令：

```bash
rtk proxy python3 training/train/edge_trafficllm_vllm/scripts/render_service_env.py \
  --adapter-name edge-traffic-v1 \
  --adapter-path /models/adapter/edge-traffic-v1
```

放行标准：

- `ENABLE_ADAPTERS=true`
- `DEFAULT_ADAPTER` 与 `DEFAULT_ADAPTER_PATH` 配置正确
- `central-edge-model-service` 成功启动
- 请求返回的内容是合法 JSON
- JSON 字段满足 `label / confidence / rationale / evidence_signals` contract

### 3.5 证据留档门

本地通过后，必须同时保留以下证据，再进入云端：

- 使用的 profile 文件
- 数据准备产物与 `manifest.json`
- 训练命令或配置快照
- adapter 产物目录名
- base vs adapter 评估报告
- 服务 env 片段
- 至少一条真实 contract 请求/响应样例
- 当前 git commit SHA

没有证据留档，不建议直接切到云端，因为云端放大后会失去本地问题定位基线。

## 4. Go / No-Go 判定

### Go

只有下面条件同时满足，才建议进入 `modelscope_full`：

- 本地 smoke 数据准备通过
- 本地真实训练产出 adapter
- 本地评估报告完整且结论可解释
- `central-edge-model-service` 成功加载 adapter
- 服务返回符合 contract 的 JSON
- 留档证据齐全

### No-Go

出现任意一种情况，都建议先停在本地修：

- 训练环境依赖不完整，无法真实产出 adapter
- 评估脚本与线上真实链路不一致
- adapter 指标比 base 更差且原因不清楚
- 服务虽然能启动，但 adapter 没有实际生效
- 返回格式不满足 contract

## 5. 建议的执行顺序

推荐严格按下面顺序推进：

1. `local_smoke`
2. `local_small`
3. `modelscope_full`

其中：

- `local_smoke` 用来证明链路通
- `local_small` 用来证明趋势稳定
- `modelscope_full` 才是云端资源投入点

不要把云端全量训练当成第一轮验收环境。

## 6. 当前最值得先补的两个点

如果要最快提升本地放行门的可信度，优先级建议如下：

1. 把 `evaluate_edge_adapter.py` 补到尽量复用 `edge-agent` 真实 prompt / parse / guardrail 路径。
2. 明确第一阶段就是 5 类训练目标，不把 `Scan` 与 `DDoS` 提前算进“已完成”。

一句话总结：

本地通过的含义，应该是“已经有足够证据证明这条训练链路值得拿去云端放大”，而不是“脚本看起来差不多能用了”。
