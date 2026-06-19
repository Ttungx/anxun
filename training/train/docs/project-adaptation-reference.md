# 面向本项目的训练适配参考

本文档把 `training/train` 内资产与项目运行时约束接起来，回答“接下来真正落地时，应该以什么为准、改哪里、哪些地方当前还没接通”。

## 1. 当前项目要交付的链路

当前目标链路不是旧的 GGUF 链路，而是：

`TrafficLLM 数据/方法 -> Qwen3.5-0.8B LoRA 训练 -> adapter 产物 -> vLLM -> central-edge-model-service -> edge-agent`

因此后续实施时，必须同时满足三层一致性：

- 训练数据与标签空间一致
- 模型输出与 `edge-agent` 分类契约一致
- 服务部署与 `central-edge-model-service` 运行时一致

## 2. 与本项目直接相关的外部真源

虽然本次重点是 `training/train`，但后续训练工作一定会依赖下面这些仓库外部文件：

| 路径 | 作用 | 当前结论 |
| --- | --- | --- |
| `services/edge-agent/app/classification_contract.py` | 分类 JSON 契约与允许标签集合 | 这是线上输出真源 |
| `services/edge-agent/app/classification_model_client.py` | 发送分类请求 | 已支持 `adapter_name or model_name` |
| `services/edge-agent/app/main.py` | 分类接入点 | 已预留 `CLASSIFICATION_ADAPTER_NAME` |
| `services/central-edge-model-service/app/config.py` | 模型服务配置 | 已支持 `ENABLE_ADAPTERS`、`DEFAULT_ADAPTER`、`DEFAULT_ADAPTER_PATH`、`VLLM_MAX_LORA_RANK` |
| `services/central-edge-model-service/start.sh` | vLLM 启动脚本 | 已支持按环境变量开启 LoRA 与挂载默认 adapter |
| `services/central-edge-model-service/app/main.py` | 请求转发逻辑 | 已支持在 adapter 模式下把默认请求指向 `DEFAULT_ADAPTER` |
| `central-edge-model-service/README.md` | 服务说明 | 已需要按当前 adapter 接入方式理解，不应再按“v1 不加载 adapter”的旧认知执行 |
| `docs/references/deployment.md` | 部署文档 | 应与当前 adapter 接入变量一起阅读 |

## 3. 线上输出契约与 `new_tun` 的差距

### 3.1 `edge-agent` 当前需要什么

`services/edge-agent/app/classification_contract.py` 当前要求模型返回 JSON，核心字段是：

- `label`
- `confidence`
- `rationale`
- `evidence_signals`

允许标签白名单是：

- `Malware`
- `Exploit`
- `C2`
- `Scan`
- `DDoS`
- `Suspicious`
- `Normal`

### 3.2 `new_tun` 当前产出的是什么

`new_tun/infer/format_output.py` 当前输出的是另一套 schema：

- `is_abnormal`
- `task_code`
- `task_name`
- `abnormal_type`
- `benign_or_malicious`
- `confidence`
- `risk_level`
- `evidence`
- `summary`
- `next_action`

这说明：

- `new_tun` 的训练与推理示例更偏“任务路由/结果包装”
- 它并不天然等于本项目 `edge-agent` 所要求的分类 JSON 契约
- 后续训练目标、评估脚本、推理 smoke，都要围绕本项目契约重新收敛

## 4. 旧方案与当前方案的本质差异

| 项目 | 旧方案 | 当前方案 |
| --- | --- | --- |
| 推理后端 | `llama.cpp` | `vLLM` |
| 部署模型 | GGUF 量化模型 | HuggingFace 原始权重 + adapter |
| 训练后处理 | merge / export / quantize | 以 adapter 作为主要交付产物 |
| 服务接入 | `llm-service` | `central-edge-model-service` |
| 目标输出 | 偏短标签文本 | 应与 `edge-agent` JSON 契约对齐 |

因此：

- 旧 GGUF 文档里关于标签归一、数据抽样、目录规划的部分仍有参考价值
- 但 merge、GGUF、Q4_K_M、`llama.cpp` 相关步骤已经不再是实施路径

## 5. `new_tun` 中真正值得继承的部分

建议后续新训练仓库优先继承以下内容：

### 5.1 训练主逻辑

直接复用或轻量包装：

- `new_tun/train/train_qwen_lora.py`

原因：

- 已支持本地和云端常见训练参数
- 已支持 resume checkpoint
- 已支持 LoRA 注入与 target modules 自动检测
- 已支持 `instruction/output` 与 `messages`

### 5.2 任务元数据的组织方式

可借鉴：

- `new_tun/config/tasks.json`
- `new_tun/utils/task_config.py`

原因：

- 任务与数据文件的绑定关系清晰
- 适合后续做“只挑选对本项目有用的数据集”的配置化裁剪

### 5.3 ModelScope 启动方式

可借鉴：

- `new_tun/modelscope/modelscope_train.py`
- `new_tun/MODELSCOPE_QUICKSTART.md`

原因：

- 当前团队已经在 ModelScope 上训练过
- 这部分经验比重新设计一套云端入口更有工程价值

## 6. 不应当继续沿用的部分

### 6.1 `new_tun/infer/`

`infer/router.py` 与 `infer/run_agent.py` 当前逻辑更像“根据关键词给输入选 task_code”，其意义是：

- 展示多 adapter 路由思路
- 验证 registry 结构是否可用

但它不应直接进入本项目线上链路，因为：

- 本项目线上并不需要这种关键字路由
- 本项目是统一分类服务，不是 task router

### 6.2 `edge_trafficllm_vllm/` 当前工作区的正确定位

这个目录现在已经不是“只剩 `pyc` 的残留区”，而是当前第一阶段本地训练工作区，已经包含：

- 数据准备脚本
- 训练包装脚本
- 评估包装脚本
- ModelScope 包装脚本
- 服务 env 渲染脚本
- 对应配置与 README

因此对它的正确理解是：

- 可以把它当作当前本地训练适配工作的落地点
- 可以继续在这里补强本地 smoke、评估与接入验证
- 但不能因为目录已经成形，就直接把它等同于“已经满足云端放量条件”

是否可以进入云端全量训练，仍应以 `local-training-validation-gate.md` 定义的本地放行门为准。

## 7. 现阶段最重要的工程判断

### 7.1 训练主线

应优先做：

- 在本项目统一标签空间上重构 stage2 数据
- 让模型输出直接逼近 `edge-agent` 的分类 JSON 契约
- 交付可被 vLLM 加载的 adapter 产物

### 7.2 服务接入主线

当前 `central-edge-model-service` 已经具备第一阶段 adapter 接入能力：

- 可以通过环境变量开启 adapter 模式
- 可以把默认 adapter 路径传给 vLLM
- 可以在请求未显式指定其他模型时，把请求路由到默认 adapter

因此当前服务接入主线的重点，已经从“有没有 adapter 支持”转为：

- adapter 是否真的被成功加载
- 默认 adapter 与 `edge-agent` 的 `CLASSIFICATION_ADAPTER_NAME` 是否一致
- 返回 JSON 是否持续满足分类 contract
- 本地验证证据是否足以支持进入云端全量训练

### 7.3 评估主线

后续测试不能只看“训练脚本跑通”，还要至少覆盖：

- 训练集 smoke 是否可跑通
- 测试集是否能按本项目标签空间正确评估
- 服务接入后 `edge-agent -> central-edge-model-service` 的请求与返回是否契约一致

并且当前建议把评估分成两层理解：

- 工程层：脚本、训练、adapter、服务是否打通
- 放行层：是否满足 [local-training-validation-gate.md](local-training-validation-gate.md) 中定义的本地放行门

## 8. 推荐的下一阶段实施顺序

如果下一步进入真正实现，建议按这个顺序推进：

1. 明确第一阶段统一标签空间，先锁定 `Malware / Exploit / C2 / Suspicious / Normal`
2. 以 `new_tun/train/train_qwen_lora.py` 为底座，持续完善 `edge_trafficllm_vllm/` 本地工作区
3. 先按 [local-training-validation-gate.md](local-training-validation-gate.md) 跑通本地 smoke
4. 再做 `local_small`，验证趋势不是偶然样本结果
5. 只有本地放行门通过，才进入云端 `modelscope_full`

## 9. 一句话结论

`training/train` 里真正值得继续相信的，是 TrafficLLM 的方法与数据、`new_tun` 这套双阶段训练代码，以及当前已经成形的 `edge_trafficllm_vllm/` 本地工作区；真正还没有做完的，是“用可靠的本地放行门证明这条链路值得被拿去云端放大”。
