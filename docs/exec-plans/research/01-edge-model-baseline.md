---
name: ms01-edge-model-baseline-research
description: MS-01 TrafficLLM 保真、MiniCPM5-1B 训练实施、数据隔离与 ModelPackage 的 bounded JIT Research
type: research
status: resolved
updated_at: 2026-08-09
---

# MS-01 Research Artifact：Edge MiniCPM5-1B 可信模型基线

## 决策问题

在不越级声明模型效果、不覆盖当前生产工件的前提下，MS-01 应如何复现 TrafficLLM 方法、修正现有数据与 train/serve 偏移，以精确固定的 MiniCPM5-1B 在 ModelScope A10 24GB 完成训练，并以本机 BF16 base + 独立 LoRA 形成可晋升、拒绝和回滚的 ModelPackage？

## Snapshot 与研究方式

- revision：`655eb133b863335f350023096558c5d6c704cf65`
- observed_at：2026-08-09
- 起始 worktree：clean；运行 SS0 后机器报告按当前 revision 刷新。
- 三个只读研究分支均使用 `opencode-go/deepseek-v4-flash`、`reasoning_effort=max`：TrafficLLM 保真、数据隔离/评估、运行时/ModelPackage。
- 需求补充后增加只读分支：MiniCPM5 官方训练配方、本地实现差距、数据/实验/quota、本机 BF16+LoRA 部署；统一使用 `opencode-go/deepseek-v4-flash`、`reasoning_effort=max`。未全文读取约 1.15GB processed data 或约 1.45GB raw data。
- Lead 只抽查 TD-020、全量入口、关键 Current Truth 与 CodeGraph 锚点；未启动训练、Docker、GPU、vLLM 或真实流量实验。

## 前置门结论

- MS-00 专属实现与 SS0-A/SS0-B 已成立；2026-08-09 Windows 全量入口通过。
- adapter 默认策略已由用户确认：`ENABLE_ADAPTERS=false`；只有经验证 ModelPackage 可显式启用 adapter。
- TD-020 已解除，MS-00 可转 `validated`，MS-01 可激活。
- 本 Research 只允许创建 `draft` Development Spec；不授权训练、模型下载、部署切换或覆盖现有 checkpoint。

## A. TrafficLLM 方法保真

### 上游可迁移事实

- 上游核心是 traffic-domain tokenization、双阶段任务体系和 task-specific PEFT，见 `training/TrafficLLM/README.md`。
- traffic tokenizer 使用 SentencePiece BPE、`vocab_size=64794`；它是可消融组件，不是已证明必须采用的项目约束。
- 上游 stage1 负责任务识别/路由；stage2 从基础模型分别训练 task adapter，并非在 stage1 adapter 上连续堆叠，见 `training/TrafficLLM/dual-stage-tuning/trafficllm_stage1.sh`、`trafficllm_stage2.sh` 和 `training/TrafficLLM/inference.py:33`。
- 上游 packet 表示包含字段 dump 和 payload hex；该表示只适用于本地 Reproduction 轨，不能直接成为探微生产/出境默认表示。
- 论文使用 6B/7B/9B 级模型；没有 0.8B 证据。论文指标只能作为外部上下文，不能作为探微 baseline。

### 当前 Tanwei 偏移

| 维度 | 当前事实 | 结论 |
|---|---|---|
| representation | 训练沿用上游 instruction/字段 dump；运行时使用五元组、flow text、few-shot JSON contract | train/serve skew，须统一生产 Adaptation 轨 serializer |
| tokenizer | 训练使用 Qwen 原生 tokenizer；运行时 `TrafficTokenizer` 只是字符/token 预算估算器 | 不得称已复现 traffic tokenizer |
| dual-stage | 当前脚本通过 `--adapter-path` 续训同一 LoRA；stage1 本地资产缺失 | “双阶段 lineage”不可验证 |
| PEFT topology | 当前只有统一 `checkpoint-128793`；上游按任务独立 PEFT | 当前工件只能作 challenger/history，不是目标拓扑 |
| prompt/output | 训练、评估、运行时 system prompt、截断方向和 token budget 不一致 | 现有指标无法干净归因 |

证据锚点：

- `training/archive/qwen35_lora_trainer.py`：旧 LoRA 续训与截断实现的冻结证据；
- `training/adapter_pipeline/dataset.py`：训练记录、映射和 runtime metadata 反解；
- `services/edge-agent/app/classification_contract.py`：当前生产 prompt 与受限输出；
- `services/edge-agent/app/traffic_tokenizer.py`：运行时预算估算；
- `training/adapter/checkpoint-128793/adapter_config.json`：当前本地 adapter 元数据。

### 三条证据轨

1. **Reproduction**：按上游表示、tokenizer、stage1→task route、独立 task PEFT 和原始评估协议复现方法；只证明方法复现。
2. **Adaptation**：采用隐私安全的生产 serializer、exact-revision MiniCPM5-1B、单一 BF16 LoRA contract adapter、确定性 capability routing 和受限 ModelPrediction；全部 optimizer step 固定在 A10 24GB，每项偏离必须有消融。
3. **Production**：固定 ModelPackage、运行时资源、失败语义、显式 adapter cutover 和回滚演练；没有证据不得切换默认模型。

## B. 数据隔离与评估

### 已纠正事实

- `training/TrafficLLM/preprocess/preprocess_utils.py:12` 对混合后的 packet 行随机 shuffle，再按 95/5 切分；没有 capture/session 隔离。
- 项目 `training/adapter_pipeline/scripts/prepare_dataset.py` 直接消费上游 train/test，切分单元仍是 packet 行。
- full manifest 可由当前代码和 plan 精确重放；旧结论“不可重放”错误。
- 真正缺陷：DoHBrw output 是完整句子，而 `map_label()` 做精确短字符串匹配；47,500 条 train 行全部落入默认 `Suspicious`，其中约一半是 benign。
- Virut/Neris 在 USTC 映射 `Malware`、在 ISCX 映射 `C2`；SVM `NORMAL_LABELS` 还包含 IRC，与 Edge plan 的 `IRC→C2` 冲突。
- 训练只有 Malware/Exploit/C2/Suspicious/Normal 五类；Scan/DDoS 无训练证据。
- eval 中可反解 runtime five-tuple 的行约 58.3%；CSIC 为 0%。无 runtime metadata 的行会回退 training-record prompt。

### 可辩护隔离等级

| 切分 | 可用性 | 证据上限 |
|---|---|---|
| 上游行级 95/5 | 当前可用，泄漏风险高 | `Dataset-Reproduced`，必须声明同源 |
| 跨 train/eval flow hash 去重 | 可由五元组、stream、时间近似实现 | 降低泄漏，不自动升级等级 |
| dataset holdout / leave-one-dataset-out | 当前最强可得 | `Lab-Generalized` 候选；仅在标签/任务可比时成立 |
| family holdout | 可做，部分家族样本少 | 弱 Lab 候选 |
| 真 capture/session holdout | 当前镜像缺 capture identity | unavailable；禁止宣称 |

demo Gmail/Miuref/Tinba 与训练家族重叠，继续只算 `Mechanics-Only`。

### 最小实验矩阵

| ID | 目的 | 对照 | 证据等级上限 |
|---|---|---|---|
| E0 | 固化 snapshot/hash、修映射、重放 manifest | 旧 manifest | Contract 前置 |
| E1 | 0.8B base 与当前 adapter 基线 | majority、确定性规则 | Dataset-Reproduced |
| E2 | runtime-aligned prompt/serializer 消融 | training-record prompt | Dataset-Reproduced |
| E3 | flow 去重与 dataset holdout | 上游 95/5 | Lab-Generalized 候选 |
| E4 | traffic tokenizer 消融 | 原生 tokenizer | Method-Reproduced / Dataset-Reproduced |
| E5 | stage1、task adapter、统一 adapter 拓扑消融 | base/单 adapter | Method-Reproduced |
| E6 | 0.8B 与 MiniCPM5-1B 效果/成本对照 | 同 snapshot、同 contract | MS-01 核心放行证据 |
| E7 | 显式 adapter cutover/rollback | base-only 默认 | Contract / Mechanics-Only |

报告至少包含逐类 P/R/F1、macro/weighted F1、混淆矩阵、contract-ok、parse failure、guardrail adjustment、分数据集/家族/prompt-mode 指标、bootstrap 95% CI、校准误差及资源成本。

## C. 运行时、资源与 ModelPackage

### 可保持稳定

- `/v1/chat/completions` 与 `/health` 服务边界；
- `CLASSIFICATION_*` 环境变量和 model/adapter 显式选择机制；
- `MODEL_SERVICE_UNAVAILABLE` 错误语义；
- Edge 七标签解析、guardrail provenance 和 behavior refinement；
- Central 不依赖模型服务，Edge→Central 仍只传结构化情报。

### 必须重新验证

- MiniCPM5-1B 的 `MODEL_PATH`、`MODEL_NAME`、vLLM BF16/static-LoRA 兼容性和 adapter target modules；
- `VLLM_MAX_MODEL_LEN`、GPU memory utilization、LoRA rank、启动时间和 healthcheck；
- Edge 30 秒客户端 timeout 与模型服务 60 秒上游 timeout；
- `MAX_TOKEN_LENGTH=690`、输出 token budget 和并发 `max_inflight=2`；
- 0.8B/MiniCPM5-1B 的启动、VRAM、RSS、吞吐、p50/p95/p99、磁盘、训练时长和单请求成本。

当前没有 0.8B 资源 baseline，也没有 MiniCPM5-1B 本地权重或 benchmark。Development Spec 必须先测基线，再预注册 candidate go/no-go 门。

### ModelPackage 最小内容

```text
package_id / immutable manifest / package hash
base model provider + exact revision + license
serializer + masking policy + tokenizer identity
evidence track + optional reproduction lineage + contract adapter hashes + PEFT config
label namespace + mapping + supported/unsupported labels
ModelPrediction schema + calibration/abstention profile
dataset/eval snapshot hashes + overlap register
training/evaluation commands + code revision + environment lock
quality metrics + uncertainty + resource benchmark
runtime compatibility + capability manifest
promotion/rejection decision + rollback target
```

权重和私有数据不进入 Git；registry 保存不可变引用、hash、来源和证据。训练 checkpoint 中的 optimizer、scheduler、rng、临时备份不得进入发布包。

## D. 旧训练资产、数据规模与成本根因

### 旧 0.8B run 的可恢复事实

- `training/tanwei-adapter-tran-log/processed_data/train.jsonl` 为 257,585 行、约 1.09GB；`eval.jsonl` 为 20,838 行、约 63MB。
- `training/adapter/checkpoint-128793/trainer_state.json` 记录 128,793 optimizer steps、1 epoch；batch=2、gradient accumulation=1，近似逐行扫完整个 train。
- 旧训练使用 BF16 LoRA，不是 QLoRA；归档的 `qwen35_lora_trainer.py` 没有 4-bit base、NF4、double quant 或 paged optimizer 支持。
- full run 关闭最终 eval；最后可见 eval 只来自 600-step fast run。train loss 从 step 20 的约 1.53 降到末期约 0.001，不能替代隔离评估。
- 用户提供的实际约束是：单卡 A10 训练 0.8B adapter 总计十几个小时。仓库缺完整训练账单和全程 wall-clock log，因此精确 GPU-hour 仍为 unknown。

### 流式审计结果

- processed train 是 6 个上游 train 文件直接拼接；无 flow 去重、长度过滤或质量采样。
- DoHBrw 47,500 行因完整句子无法命中短标签 mapping，全部错误落入 `Suspicious`；其中 benign/malicious 约各半。
- app53 102,600 行全部映射为 `Normal`，占总训练集 39.8%，占 `Normal` 约 72.5%；其原始 54 类语义被抹平。
- 可提取 five-tuple 的 train 行中约 60.3% 是同 flow 重复展示；eval 唯一 flow 中约 65.1% 已出现在 train。
- 使用当前 0.8B tokenizer 抽样 4,000 行：full token p50≈903、p90≈1,798、p99≈5,008；约 45.1% 超过旧 `max_length=1024`。
- 旧 tokenizer 逻辑从完整序列左侧裁掉 token，优先保留尾部和 assistant output；长样本可能丢失 system/task 指令。约 95% 计算消耗在上下文，监督输出仅约 50 token。

结论：旧 257,585 行不能直接作为 MiniCPM5-1B 训练输入。真正的成本控制顺序是先修标签和隔离，再按 flow/dataset/label 覆盖做去重与采样，最后才选择 GPU。

### 分级数据策略

1. `local-preflight`：每个有合格 gold evidence 的标签 64–128 条，不做 optimizer step；只验证 serializer、mask、cache identity、base contract、训练 dry-run 和 evaluator mechanics。
2. `cloud-pilot`：约 2,000–5,000 条，在 A10 先做 20–50 step smoke，再扩到总计 50–200 optimizer steps；覆盖 dataset×label×length 分层，用于吞吐、显存、resume、契约和 quota 外推。
3. `candidate`：默认 10,000–50,000 条、1 epoch 上限，并同时设置实际 training-token hard cap；规模由 flow 去重后的覆盖率和学习曲线决定，不以“用完全量”为目标。
4. 257,585 行全量 run 需要独立 quota 授权；不得由 `candidate` 自动升级。

数据生成必须做到：field-aware truncation，先裁减可选 flow evidence，再渲染 chat template；固定 system/task 指令和 assistant gold output 不得被通用头裁或尾裁删除。

## E. MiniCPM5-1B 精确基座与训练实施

### 精确身份与适用性

| 项目 | 固定值/结论 |
|---|---|
| repo | `openbmb/MiniCPM5-1B` |
| revision | `4e9de7a0778dc1c362e983e6858f0e77542cbdca` |
| variant | 官方 RL+OPD 终版；`-SFT` 只在终版 contract 行为失败时作为预注册消融，不自动训练 |
| architecture | text-only `LlamaForCausalLM`，约 1.08B 参数；不用视觉 loader，不要求 `trust_remote_code` |
| license | Apache-2.0；发布前仍保存所下载 revision 的 license hash |
| tokenizer/template | 原生 ChatML-style template；训练和推理必须绑定同 revision tokenizer/template |
| canonical deployment | exact BF16 base + 独立 LoRA，由 vLLM 静态加载；不 merge、不量化 |

事实源：[MiniCPM5-1B model card](https://huggingface.co/openbmb/MiniCPM5-1B)、[OpenBMB TRL fine-tuning recipe](https://github.com/OpenBMB/MiniCPM/blob/main/docs/finetune/trl.md)、[OpenBMB vLLM deployment recipe](https://github.com/OpenBMB/MiniCPM/blob/main/docs/deployment/vllm.md)。

选择终版而非 Base：当前任务是受限指令跟随和 JSON 分类，不值得重新支付通用对话 SFT 成本。Production Adaptation 从固定终版新建一个 contract LoRA；历史 stage1 adapter 只留 Reproduction 轨，不续接到 production lineage。adapter 独立保存但必须绑定 exact base revision；更换 base 不能假设旧 adapter 可直接复用。

### 官方配方转为项目约束

- 主训练路径：TRL `SFTTrainer` + PEFT，`assistant_only_loss=True`；训练专用 template 只用于生成 loss mask，不得保存为部署 tokenizer。
- 推理重新加载原始 tokenizer/template；服务端固定 `enable_thinking=false`。no-think generation prompt 的空 `<think></think>` scaffold 必须纳入 train/serve 一致性和 JSON parser 测试。
- LoRA：`r=16`、`alpha=32`、`dropout=0.05`、`bias=none`；target modules 固定并验证 `q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj`。
- 优化起点：BF16、SDPA、`use_cache=false`、gradient checkpointing、`use_reentrant=false`、lr `2e-4`、warmup ratio `0.03`、cosine、seed `42`、`packing=false`。它们是首轮 profile，不是已证明最优超参。
- train 与 serve 使用独立、锁定环境；不能为复用一个 venv 强行混装不兼容的 Transformers/TRL/vLLM 版本。
- 128K 上下文不是任务目标。`max_length` 必须由 canonical serializer 的 MiniCPM tokenizer 审计决定，候选上限 2048；不得直接继承 tokenizer 的超大 `model_max_length`。

### 三档实验 profile

| profile | 目的 | 初始数据/步数 | 初始序列与 batch | 硬停止条件 |
|---|---|---|---|---|
| `local-preflight` | 数据、tokenizer、template/mask、cache identity、base contract 和训练命令 dry-run | 每个有合格 gold 的标签 64–128 条；不做 optimizer step | sequence 1024/2048 长度审计；本机 BF16 base inference | hash、mask、no-think、schema 或 base load 任一失败即停 |
| `cloud-pilot` | A10 上先做 20–50 step smoke，再扩至 50–200 step 实测吞吐、显存、padding、checkpoint/resume 和 quota | 2,000–5,000 条 | A10 24GB；BF16；max_length 2048；官方起点 batch 4 × grad accumulation 4 | 2 小时、200 steps、NaN、OOM 两次、resume 失败或 contract 退化 |
| `candidate` | 同一 A10 环境中的单一有界正式候选 | 10,000–50,000 条；1 epoch 上限并另设 training-token cap | pilot 固定 micro-batch/checkpoint 周期；max_length 2048 | step/token/wall-clock/quota 任一 hard cap；吞吐低于 pilot 稳态 70% 或 contract 回退即停 |

所有 optimizer step 都在 ModelScope A10 24GB 执行。本机只做数据/模板/训练命令前验、base runtime 和最终 adapter 部署验收；MS-01 不引入 QLoRA 或 bitsandbytes。

### 云环境选择

- 唯一训练主机固定为魔搭/ModelScope A10 24GB Notebook；每次会话仍须记录 `nvidia-smi`、驱动、镜像、Python/PyTorch/CUDA、会话限制、持久盘和剩余额度，防止平台环境漂移。
- checkpoint、token cache、manifest、metrics 和 adapter 必须落持久目录；G1 必须主动中断并验证跨进程 resume。免费 Notebook 不具备可靠常驻 SLA，因此不作为 MS-01 生产推理前提。
- 训练固定 BF16+SDPA，不增加 AMD/ROCm、QLoRA、flash-attn 或第二云平台分支。A10/quota 不可用时停止并重新规划，不自动切换付费资源。

### 云训练门与预算方法

必须按顺序执行：

```text
G0 local-free
-> G1 A10 cloud pilot
-> G2 measured extrapolation and quota approval
-> G3 bounded candidate run
-> G4 evaluate/export/download/cleanup
-> G5 local BF16 deployment qualification
```

- G0：本地完成数据修正、manifest/hash、MiniCPM token length、serializer/mask、cache-key、base-only contract、训练命令 dry-run 和测试；不做反向训练。
- G1：A10 先跑 20–50 steps 机械 smoke，再扩到总计 50–200 steps；必须验证 checkpoint、强制中断后 resume、tokens/s、peak VRAM、padding ratio、eval subset 和每百步 quota 消耗。
- G2：按 `remaining_training_tokens / measured_effective_tokens_per_second / 3600` 外推 GPU-hours，增加加载、eval、导出和一次失败缓冲；与剩余免费 quota 比较，理论 TFLOPS 不授权 candidate。
- G3：预注册 step/token/wall-clock/quota 四重 hard cap；OOM 两次、NaN、吞吐低于 pilot 70%、contract regression 或额度达到 90% 时自动停止并保留失败证据。
- G4：保存 adapter、原始 tokenizer identity、manifest、环境锁和报告；下载并校验 hash 后关闭 Notebook。不导出 merged 或 quantized 权重。
- G5：本机用 exact BF16 base + adapter 启动 vLLM，完成 readiness、warmup、contract、context、并发、显存、soak、cutover 和 rollback。

数值预算不在 pilot 前臆测。当前只预注册 G1 墙钟不超过 2 小时；candidate 的 GPU-hour/quota 上限由 G1 实测外推后交 owner 确认。ModelScope quota 不足时停止，不引入隐式付费备份。

## F. RTX 4060 8GB BF16 base + 独立 LoRA 部署

### 本机事实

- NVIDIA GeForce RTX 4060 Laptop GPU，`nvidia-smi` 报告 8,188MiB VRAM；Windows WDDM 桌面应用会占用显存。
- 主机约 32GB RAM；当前仓库在 E: 有足够模型缓存空间，但部署前仍需检查可用 RAM、磁盘和桌面显存占用。
- Edge client 30s timeout 早于 model-service 60s upstream timeout；本地 package 的端到端 p95 必须低于 30s。

### 推荐路线

保留现有 `central-edge-model-service` OpenAI-compatible HTTP 契约和 vLLM upstream，直接加载 exact BF16 Hugging Face base；accepted adapter 通过已有静态 `--enable-lora --lora-modules name=path` 机制挂载。base 与 adapter 均保持只读、不可变，不 merge、不生成 GGUF、不做权重量化。

OpenBMB 官方将 vLLM 定义为 BF16/FP16 OpenAI server 路径，并要求 `vllm>=0.21`。仓库当前固定 `vllm==0.19.0`，实施必须先升级并完成兼容验证；这不是当前已可运行事实。

adapter 切换采用版本化配置 + 服务重启，不在 MS-01 启用 vLLM runtime LoRA update API。每个 adapter 绑定 exact base、tokenizer/template、serializer、label mapping 和 serve environment；base 更新视为新 major ModelPackage，旧 adapter 不自动兼容。

### 本机放行门

- 默认 context 从 2K 开始，4K 是候选上限；8K 只做失败边界测试，不作为默认配置。
- concurrency=1 为基线；并发提升必须单独验证。
- steady-state VRAM 至少保留 1GB 余量；启动和长请求不得 OOM。
- 端到端 p95 ≤25s，给 Edge 30s timeout 留恢复余量。
- 显式设置 `dtype=bfloat16`、`max-model-len=2048` 起点和保守 GPU memory utilization；不得让原生 128K 上下文隐式占用本机预算。
- 服务端机械注入 `chat_template_kwargs.enable_thinking=false`，不能依赖每个调用方自觉传参。
- readiness 必须同时证明 proxy 与 vLLM upstream 可用，并在流量切换前完成固定分类 warmup；liveness 不等于 ready。
- 记录 startup、warmup、prefill/decode tokens/s、p50/p95/p99、VRAM、RSS、2K/4K context、1h soak 和 restart rollback。

ModelPackage 除原有内容外，必须包含 base artifact hashes、adapter hashes、serve environment lock、dtype、max context/concurrency、no-think policy、readiness/warmup、本机 benchmark、active/previous package pointers 和 rollback report。共享 base cache 不按 adapter 重复复制；至少保留当前与上一 accepted adapter。

## 已确认项目决策

1. adapter 默认禁用；ModelPackage 验证通过后显式启用。
2. 当前 0.8B base、0.8B adapter、majority/规则基线均为比较器，不是目标成功证据。
3. Production Adaptation 轨采用 runtime-aligned、无默认 raw payload 的 canonical serializer；上游 payload 表示只留 Reproduction 轨。
4. Scan/DDoS 保持 unsupported，直到有合格数据；不得用 fail-closed 路径冒充训练覆盖。
5. 不改 MS-02 的多路径/模型故障降级闭环；MS-01 只测量当前失败语义和资源风险。
6. Adaptation 唯一基座固定为 `openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca`；未满足收益、资源、contract 或回滚门时可被拒绝，拒绝是有效 Milestone 结果。
7. 所有训练固定使用 ModelScope A10 24GB Notebook；本机承担无反向前验、BF16 adapter 验收和默认部署，不承担 optimizer step。
8. Production 使用从终版 checkpoint 新建的单一 contract LoRA；历史 stage1 不进入 production lineage。
9. 训练只走 BF16 LoRA；MS-01 不引入 QLoRA、merge、GGUF 或部署量化。
10. adapter 独立保存并绑定 exact base revision；base 变更必须重新做训练兼容、质量和本机部署验证。
11. 本地 canonical runtime 固定为 BF16 base + static LoRA + vLLM；量化只有未来新证据和新决策才能重新进入计划。

## Evidence Debt 与开放项

- ED-01-01：无真 capture identity，证据上限受限。
- ED-01-02：DoHBrw、Virut/Neris、IRC、APT→C2 和 app53 单源主导需标签决策与测试。
- ED-01-03：stage1 adapter 与双阶段 lineage 缺失。
- ED-01-04：训练/评估/运行时 serializer、prompt、截断和 token budget 漂移。
- ED-01-05：无 0.8B/MiniCPM5-1B LLM quality/resource baseline。
- ED-01-06：无 ModelPackage、promotion/rejection/rollback machinery。
- ED-01-07：精确 base 与 A10 24GB 已确认；实际驱动/镜像/会话/quota 与 candidate 时间预算尚未实测。
- ED-01-08：运行时只支持 task failure，无模型故障降级；降级实现属于 MS-02。
- ED-01-09：model-service README、max token 和模型路径存在部分历史漂移，实施时需同步 Current Truth。
- ED-01-10：旧 train/eval 存在约 65.1% 可提取唯一 flow overlap；未生成隔离 candidate snapshot。
- ED-01-11：训练核心仍有多模态优先 loader、thinking/cache-key、stage1 必填和旧截断问题；未完成 local-preflight。
- ED-01-12：训练 provider/GPU 已固定为 ModelScope A10 24GB；实际会话/quota、持久化和自动熔断尚未实测。
- ED-01-13：已关闭；MiniCPM5-1B 终版、exact revision 与 fresh contract LoRA 已由用户确认。
- ED-01-14：本机 MiniCPM5 vLLM BF16 未验证；当前 `vllm==0.19.0` 低于官方 `>=0.21`，no-think、显式 max-model-len、readiness、soak 和 restart rollback 均缺证据。

## Research → Spec 决定

研究门通过，可创建 `draft` Development Spec：

- TrafficLLM 五维偏移、数据泄漏、标签污染、运行时资源和 ModelPackage 差距已枚举；
- adapter 默认策略已确认，MS-00 全量入口已绿色；
- exact model、A10 24GB 训练和本机 BF16+LoRA 部署方向已确认；数据决策、quota/resume 和本机 vLLM benchmark 被限制为 Spec 的 approval blocker，不会在文档中伪造；
- 不存在会改变 MS-01 边界但仍未调查的本地高影响未知。

Spec 可据此修订，但在数据 profile 规则、A10 持久化/resume、candidate token-cap 决策和数值 go/no-go 门确认前只能保持 `draft`，不得授权下载、训练或部署切换。实际 A10 环境与 quota 由批准后的 G1 preflight 绑定。
