---
name: ms01-edge-model-baseline-development
description: 已被 flow-level Representation v2 取代的 MS-01 初版实施规格
type: development-spec
status: superseded
updated_at: 2026-08-11
---

# MS-01 Development Spec：Edge MiniCPM5-1B 可信模型基线

## 状态与授权

本 Spec 已由 [MS-01 Development Spec v2](01-edge-model-baseline-v2.md) 取代。旧 G0 mechanics 与当时决策保留用于审计；所有尚未实施的 G1-G5 授权撤销，不得据此修改代码或启动 A10。

> **Supersession reason：** [TrafficLLM Alignment Review](../research/01a-trafficllm-alignment-review.md) 发现五字段信息坍缩、packet/flow 样本错配、双向分组缺陷、上游 split 泄漏和 CSIC 模态混入；用户已接受先重建 flow-level Representation v2 与 split 的 R1。下文只代表初版历史规格。

已关闭 exact-base blocker：

```text
repo: openbmb/MiniCPM5-1B
revision: 4e9de7a0778dc1c362e983e6858f0e77542cbdca
variant: RL+OPD final checkpoint
architecture: text-only LlamaForCausalLM
license: Apache-2.0
production adaptation: fresh single contract LoRA; no stage1 continuation
```

批准时已关闭的决策：

1. DoHBrw 使用完整句子显式映射；Virut/Neris 因跨数据集冲突隔离；IRC 保留 C2；DAPT-2020 因普通 DHCP 的 Normal/C2 冲突整体隔离；app53 只提供 Normal；`Suspicious`、`Scan`、`DDoS` 明示 unsupported；
2. ModelScope 环境固定 A10 24GB、Ubuntu 22.04、CUDA 12.8.1、Python 3.12、PyTorch 2.10.0；持久目录和剩余 quota 由每次 G1 preflight 实录；
3. 用户授权 RTX 4060 仅做 1 optimizer step 的受控 harness smoke；它不产生质量结论；
4. profiles 固定为 local 1 step、A10 pilot 100 step/300 万 token/2h、candidate 1 epoch/2000 万 token/4h；
5. quality/contract/resource/rollback 数值门按本 Spec Approval 表预注册，结果产生后不得回改。

训练表示只使用 Edge 当前实际提供的 `ip.len`、协议、源/目的端口和 TCP flags；绝对时间、frame number、stream ID、MAC、checksum、payload/raw/hex 不进入模型输入。上游只提供类别标签，不能据此伪造置信度或解释，因此 gold 固定 `confidence=null`、空 rationale/evidence；置信度校准是独立资格门。

## 可验证结果

形成一个可以被接受或拒绝的 MiniCPM5-1B candidate：

- TrafficLLM Reproduction 与 Tanwei Adaptation 分轨，偏离项有消融证据；
- 数据 snapshot、映射、切分、去重和 overlap 可重放；
- 0.8B base/adapter、简单基线与 MiniCPM5-1B candidate 使用同一评估合同；
- ModelPackage 内容不可变、来源可审计、权重不进 Git；
- adapter 默认保持禁用，candidate 只能显式 cutover；
- 效果、资源/quota、失败和回滚证据足以作 promotion/rejection 决定；
- 未达到放行门时保留当前 0.8B，并把拒绝结果作为有效 Validation。

本 Milestone 不要求把 MiniCPM5-1B 设为生产默认值。

## 当前基线

- 当前共享模型服务运行 Qwen3.5 0.8B 路径，通过 OpenAI-like 非流式接口供 Edge 调用；它保留为历史比较器，不因同名家族自动成为主候选。
- 当前本地 `checkpoint-128793` 是统一 LoRA 历史工件；没有可验证 stage1 lineage、ModelPackage 或 label 指标报告。
- full adapter run 使用行级随机上游 split，batch=2 跑到 128,793 steps，且关闭 full-run evaluation；训练脚本是 BF16 LoRA，不支持 QLoRA。
- DoHBrw mapping 死配置污染 `Suspicious`；Virut/Neris、IRC 和 APT→C2 仍有标签冲突。
- processed train 257,585 行中，可提取记录约 60.3% 是同 flow 重复展示；eval 唯一 flow 中约 65.1% 已出现在 train。
- tokenizer 抽样显示约 45.1% 样本超过旧 1024-token 上限；当前保尾裁剪可能删除 system/task 指令。
- 训练、评估与运行时 prompt/serializer/截断/token budget 不一致。
- 当前没有 0.8B 资源报告、MiniCPM5-1B 本地权重或 MiniCPM5-1B 资源报告。
- 本机为 RTX 4060 Laptop 8GB、约 32GB RAM；用户已确认无需量化。G5 benchmark 用于固定 context、并发和显存余量，不再把量化作为可部署性的前提。
- 模型服务不可用会使检测任务失败；安全降级闭环属于 MS-02。

## 目标证据轨

### R：TrafficLLM Reproduction

在固定小型 snapshot 上复现并记录：

- 上游字段 dump/preprompt；
- traffic SentencePiece tokenizer；
- stage1 task identification；
- 独立 task-specific PEFT；
- 上游 label-file 评估。

R 轨只回答“方法是否可重放”；payload 只留本地受控实验，不进入生产 serializer、Central 或外部 LLM。

### A：Tanwei Adaptation

建立生产候选。基座和 adapter 拓扑已确认，训练执行仍等待本 Spec 批准：

- runtime-aligned canonical traffic serializer；
- `openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca` exact pinned base；
- 在 ModelScope A10 24GB 从终版 checkpoint 新建 BF16 LoRA 单一 contract adapter；不引入 QLoRA 或第二训练硬件分支；
- 确定性 capability routing，不让 stage1 LLM 决定安全事实；
- 结构化、受限 ModelPrediction；
- contract 允许五类 Adaptation 标签；只有具备合格 gold 的标签可列为 training-supported，Scan/DDoS 明确 unsupported；
- calibration/abstention profile 只作为 package 元数据和评估结果，不在本 Milestone重构 MS-02 runtime。

### P：Production qualification

- immutable ModelPackage；
- A10 训练、checkpoint/resume、quota 熔断和 provenance；
- adapter-only canonical artifact、本机 vLLM BF16 base + static LoRA compatibility、readiness/warmup 和 restart rollback；
- quality/resource benchmark；
- 显式 adapter cutover；
- base-only rollback；
- promotion/rejection decision。

## 范围

### 1. 数据正确性和 snapshot

- 修正 DoHBrw 完整句子 output 的 label normalization；禁止默认落 `Suspicious` 掩盖 mapping miss。
- 为 Virut/Neris、IRC、APT→C2 和 app53 单源主导建立显式 Decision Log、冲突测试和分层报告。
- 原始标签、规范化标签、mapped label、gold label 全链保留 provenance。
- 生成不可变 train/eval manifest：文件 hash、plan/profile hash、代码 revision、计数、标签分布、prompt mode、runtime metadata 覆盖率。
- 对 train/eval 做 flow-key 去重；记录碰撞、删除和剩余 overlap。
- `candidate` snapshot 对所有可提取 flow 要求 train/eval overlap=0；无法提取 identity 的数据单列，不与该结论混写。
- `app53` 按原始 app/source 分层设 cap，不允许单源 `Normal` 主导；DoHBrw 修复后不得继续产生伪 `Suspicious` gold。
- `Suspicious` 可以保留为运行时允许标签或 abstention/fallback，但没有合格 gold evidence 前不得宣称是训练覆盖类。
- 生成 `local-preflight`、`a10-pilot`、`a10-candidate` 三个不可变 profile；candidate 默认 10,000–50,000 行、1 epoch 上限，并同时设置 training-token hard cap。任何 profile 只从修复、去重后的池中分层抽取。
- 增加 dataset holdout/family holdout 配置；没有 capture identity 时字段必须为 `unavailable`，不能写 `isolated`。

### 2. Canonical serializer

生产 Adaptation 轨必须复用一个 canonical serializer，统一：

- five-tuple、protocol、packet/byte/time summary；
- 允许的 flow text 与结构化 evidence；
- system prompt、few-shot、输出 schema；
- input/output token budget、截断方向和截断审计；
- training/evaluation/runtime 的 serializer version/hash。

截断必须 field-aware：先裁可选 evidence/payload，再渲染 chat template；system/task 指令和 assistant gold output 均不得被通用头裁或尾裁删除。`local-preflight` 同时审计 1024/2048，A10 pilot 与 candidate 以 2048 为固定上限。首轮固定 `packing=false`。

默认不包含 raw payload、packet hex 或完整 L7 内容。Reproduction 轨的上游 payload 表示必须物理/逻辑隔离并标记 `research-local-only`。

### 3. MiniCPM5-1B 训练核心

#### 3.1 代码职责

- 以 `training/archive/qwen35_lora_trainer.py` 仅作行为参考，在 `training/adapter_pipeline/trainer.py` 建立模型无关 trainer；归档代码不得被当前路径导入，不能保留两套可执行 trainer。
- 使用 `AutoModelForCausalLM`、exact `revision`、`trust_remote_code=false`；生产路径删除多模态 loader 优先探测。
- 使用 TRL `SFTTrainer` + PEFT `assistant_only_loss=true`。训练专用 `{% generation %}` template 只在内存中生成 label mask；adapter 输出不得捎带训练专用 tokenizer。
- 推理和评估重新加载 exact base 的原始 tokenizer/template，并固定 `enable_thinking=false`。template kwargs 必须进入 token cache identity；thinking 模式变化必须使缓存失效。
- `train_edge_adapter.py` 与 `modelscope_train.py` 的 stage1 adapter 改为可选。Production 未提供 stage1 时必须从 exact base 新建 LoRA；Reproduction 仍可显式传 lineage。
- MiniCPM 模型知识进入 immutable config/manifest，不散落硬编码；训练入口启动时验证 architecture、target modules、template、EOS/PAD 和 revision。
- train 与 serve 使用独立环境锁。官方当前要求 Transformers `>=5.6`、TRL `>=0.21`；G1 必须在实际 A10 镜像解析并 pin 完整 lock，不能预先伪造上界。serve 另按官方 MiniCPM vLLM `>=0.21` 路线锁定，不能复用训练 venv。

#### 3.2 首轮 LoRA 配置

```yaml
precision: bf16
attn_implementation: sdpa
use_cache: false
gradient_checkpointing: true
gradient_checkpointing_use_reentrant: false
lora_r: 16
lora_alpha: 32
lora_dropout: 0.05
lora_bias: none
lora_targets: [q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj]
learning_rate: 2.0e-4
lr_scheduler: cosine
warmup_ratio: 0.03
seed: 42
packing: false
assistant_only_loss: true
enable_thinking: false
```

该配置是官方 recipe 对齐的实验起点，不是最优性结论。未经 pilot 不扫 rank/lr；若训练不稳定，只允许在新 experiment identity 下做一次有理由的消融。

#### 3.3 有界 profiles

| profile | 数据与步数 | batch/sequence 起点 | 必须证明 | 停止条件 |
|---|---|---|---|---|
| local-preflight | 18 train / 9 eval；1 optimizer step（受控 harness smoke） | RTX 4060；BF16；batch 1；1024 | data/hash、template/mask、base forward、backward/update、adapter save/reload | 10 分钟、2 step 硬上限、任一 hash/mask/schema/base-load/OOM/NaN 失败 |
| cloud-pilot | 每 dataset×label 最多 128 train / 32 eval，且每 label 全局最多 256；100 steps | A10 24GB；BF16；batch 4 × grad accumulation 4；2048；gradient checkpointing | tokens/s、VRAM、padding、checkpoint、强制中断/跨进程 resume、quota 外推 | 2 小时、300 万 token、NaN、OOM×2、resume 失败或 contract 回退 |
| candidate | 每 dataset×label 最多 2500、每 label 全局最多 5000；1 epoch 上限 | 同一 A10；pilot 锁定 micro-batch/checkpoint 周期；2048 | 单一候选训练、固定 holdout、完整报告和 package | 2000 万 token/4h/quota hard cap；吞吐低于 pilot 稳态 70% 或 contract 回退 |

除已记录的本地 1-step harness smoke 外，所有有效训练 optimizer step 固定在 ModelScope A10 24GB。每档记录 loss、eval loss、grad norm、lr、tokens/s、samples/s、peak VRAM、padding ratio、step wall-clock、checkpoint 耗时和 environment snapshot。pilot 使用官方安全起点；只有测得稳定显存余量后，才允许用同一数据做一次 batch 4×4 与 8×2 吞吐对照并锁定 candidate 配置，不做开放式超参搜索。

#### 3.4 A10 preflight、缓存与恢复

- 每个 Notebook 会话把 GPU 型号/显存、驱动、CUDA、Python、PyTorch、Transformers、TRL、PEFT、Datasets、镜像标识、剩余 quota、持久盘路径/空间写入机器可读 environment manifest；不是 A10 24GB 或 BF16 smoke 失败即停。
- base 优先按 Hugging Face exact revision 获取；若使用 ModelScope 镜像，必须记录 mirror identity，并以 `config`、tokenizer、chat template、safetensors 文件 hash 证明与 exact base artifact 一致。
- token cache identity 必须包含 dataset/profile manifest、serializer hash、tokenizer/revision、training-only template hash、`enable_thinking`、max_length 和 truncation policy。任一变化都重建缓存。
- checkpoint 是唯一 resume 真源，至少含 trainer state、optimizer、scheduler 和 RNG；resume 后验证 global step、epoch、sample/token cursor 单调连续。候选 `save_steps` 由 pilot 设置，使 checkpoint 恢复点目标间隔不超过 20 分钟，保留最近 2 个和最终 adapter。
- 所有 checkpoint、cache、logs、manifest、reports 和 adapter 写入持久目录；输出先写临时目录，hash 完整后原子晋升。Notebook 本地临时盘不得成为唯一副本。
- quota 到 90%、NaN、OOM 两次、resume 不连续、数据/hash 漂移、contract regression 任一触发受控停止；停止必须先 flush 日志和保留最近完整 checkpoint。

### 4. Baseline comparators

同一 snapshot 和 evaluator 下运行：

- majority-class；
- deterministic rule/guardrail；
- SVM anomaly 视图，不能伪装多类比较器；
- 0.8B base；
- 0.8B current adapter；
- MiniCPM5-1B base；
- MiniCPM5-1B contract adapter；
- 必要的 tokenizer、stage、PEFT、serializer 和 label mapping 消融。

历史比赛数字和 `checkpoint-128793` train loss 不进入放行判断。

本 Milestone 只训练 MiniCPM5-1B。失败时停止并重开模型规格决策，不在同一预算内自动切换另一家模型。

### 5. Evaluation report

每份报告必须绑定 Evidence Claim，并包含：

- per-label precision/recall/F1、macro/weighted F1、accuracy、confusion matrix；
- contract-ok、parse failure、guardrail adjustment、unsupported/abstention；
- dataset/family/prompt-mode/runtime-metadata 分层；
- bootstrap 95% CI、seed 和重复次数；
- calibration error/Brier 或明确“不支持 calibration”；
- startup、p50/p95/p99、throughput、tokens/s、VRAM、RSS/CPU、disk、训练时长和 quota 用量；
- padding ratio、training tokens、每百步 wall-clock、GPU-hour、quota per million training tokens、pilot 外推与实际偏差；
- 能证明、不能证明、失败、Evidence Debt。

Dataset holdout 只有在标签语义和任务边界可比时才可候选 `Lab-Generalized`；否则降为 `Dataset-Reproduced`。

### 6. ModelPackage

机器可读 manifest 至少包含：

```text
schema_version / package_id / package_sha256
base_model.provider / repo / revision / license / artifact hashes
serializer.version / hash / masking policy
tokenizer.identity / revision / added tokens / hash
evidence track / optional reproduction lineage / contract adapter / PEFT config / adapter hashes
label namespace / mapping / supported / unsupported labels
prediction contract / calibration / abstention profile
dataset and evaluation snapshot refs / overlap register
training and evaluation commands / code revision / environment lock
quality and resource reports / known limits / evidence debt
runtime compatibility / promotion status / rollback target
cloud provider / GPU / quota snapshot / run cap and actual usage
serve backend/version/dtype / max context/concurrency / no-think policy
base cache identity / active and previous adapter refs / local resource benchmark
readiness/warmup/soak report / cutover and rollback evidence
```

发布包排除 optimizer、scheduler、rng、临时 checkpoint、缓存和备份目录。权重可在外部 artifact store；Git 只保存 manifest、hash、来源、报告和获取规则。

canonical 交付是 exact BF16 base reference + adapter-only artifact；adapter 不能脱离 exact base revision 宣称兼容。base 权重进入共享、只读、按 hash 寻址的本地 cache，不随每个 adapter package 重复复制；adapter package 保留自身 manifest、权重、报告和 runtime config。MS-01 不生成 merged、GGUF 或 quantized 派生物。

#### 6.1 长期模型生命周期

- **同一 base 更新 adapter**：每次训练生成新的 immutable adapter package；以当前 active package 为 champion，在同一冻结 evaluator 上比较 challenger，accepted 后通过静态重启切换。旧 adapter 不覆盖，至少保留 active 与 previous。
- **更换 base**：视为新的 major ModelPackage 和新实验身份；旧 adapter 不跨 base 复用，必须重新完成 serializer/template compatibility、训练、全量评估、本机资源和 rollback 门。
- **修改 tokenizer/template/serializer/label mapping**：即使 base 不变，也产生新 evidence identity 和缓存命名空间，禁止把旧报告继承为新 package 证据。
- **闭环数据**：Correction、agent artifact 和模型自标结果仍是隔离 Learning Candidate；MS-01 只预留 lineage 字段，不自动触发训练。未来 MS-07 仍须通过不可变 snapshot、challenger、离线评估和显式 promotion。
- **运行环境更新**：vLLM、Transformers、CUDA 或 driver 变化生成新 runtime compatibility report；模型质量报告不自动证明新 runtime 可部署。

### 7. Explicit cutover 与 rollback

- Compose 默认 `ENABLE_ADAPTERS=false`、空 adapter 名称/路径。
- 只有 package status=`accepted` 且路径/hash 校验通过，部署材料才可显式生成 `ENABLE_ADAPTERS=true`。
- cutover 不覆盖 base 或旧 adapter；旧 package 保持可引用。
- v1 只使用启动时静态注册的单 adapter；切换通过版本化 package pointer/config + 服务重启完成，不开放 runtime LoRA update API。
- 服务启动后先验证 exact package identity、vLLM upstream readiness 和固定分类 warmup，再切换流量；proxy liveness 不能冒充模型 ready。
- rollback 恢复同一 MiniCPM base-only、上一 accepted adapter，必要时退回当前 0.8B accepted baseline；验证 `/health`、classification contract 和错误语义。
- 未通过 package 验证的本地 checkpoint 不得成为默认 adapter。

计划路线保持现有 OpenAI-compatible HTTP 契约和 vLLM upstream，设置 `dtype=bfloat16`、受限 `max-model-len`，通过 `--enable-lora --lora-modules name=path` 加载 accepted adapter。Current Truth 只有在本机 Validation 通过后才能更新。

### 8. ModelScope A10 24GB training 与 quota 熔断

```text
G0 local-free
-> G1 A10 20-50 step smoke, then expand to total 50-200 steps
-> G2 measured quota extrapolation + owner approval
-> G3 bounded candidate run
-> G4 evaluate/export/download/cleanup
-> G5 local BF16 deployment qualification
```

- G0 必须完成数据修正、manifest/hash、MiniCPM token length、serializer/mask/cache identity、base forward 与 adapter artifact reload；用户授权且只允许 1 个 optimizer step 验证 backward/update/save，不作质量判断。
- 唯一训练环境是 ModelScope A10 24GB；每次会话实际 GPU、驱动、CUDA、镜像、包锁、会话限制、持久盘和剩余 quota 写入 preflight report。
- G1 固定 BF16 LoRA+SDPA，先 20–50 step smoke，再扩到总计 50–200 steps；记录 tokens/s、samples/s、peak VRAM、padding、loss/grad norm、checkpoint 耗时、强制中断/resume 和 quota 消耗。
- G2 只使用 pilot 的 `remaining_training_tokens / measured_effective_tokens_per_second / 3600` 外推并与剩余 quota 比较；理论 TFLOPS 不能授权 candidate。
- G3 同时设 step、training token、wall-clock 和 quota hard cap。OOM 两次、NaN、吞吐低于 pilot 的 70%、contract regression 或额度使用达到 90% 时受控停机。
- G4 保存 adapter、原始 tokenizer identity、manifest、environment lock 和报告；下载并校验 hash 后关闭 Notebook。不做 merge 或量化。
- G5 使用本机 exact BF16 base + adapter 完成部署资格验证。

G1 墙钟硬上限暂定 2 小时。candidate GPU-hour/quota 上限由 G1 实测外推后填入 Approval 表；quota 不足时停止并重新规划，不自动切换付费云。

Cloudflare Tunnel 只允许把 Notebook 临时暴露给受控 evaluator 做开发验证；必须鉴权、最小暴露、会话结束即撤销。Notebook 的空闲回收和会话上限使其不能成为本 Milestone 的生产可用性前提，也不替代本机回滚包。

### 9. RTX 4060 8GB BF16 vLLM 部署门

- default context 从 2K 开始，4K 为候选上限；8K 只做边界测试。
- concurrency=1 为基线；提升并发必须单独验证。
- steady-state VRAM 至少保留 1GB；不得依赖桌面应用偶然释放显存。
- Edge client timeout 为 30s，因此端到端 p95 目标 ≤25s。
- 显式 `dtype=bfloat16`、`max-model-len=2048`、`gpu-memory-utilization=0.70` 起步；4K 或更高 utilization 只有独立 benchmark 通过后可启用，原生 128K 不能进入默认配置。
- 当前 `vllm==0.19.0` 必须升级到 MiniCPM 官方支持的 `>=0.21` 并锁定实际可运行版本；Docker build、proxy contract 和 LoRA load 必须回归。
- proxy 必须服务端固定 `chat_template_kwargs.enable_thinking=false`；非空 think leakage 必须为 0。
- readiness 同时覆盖 proxy、vLLM、base/adapter identity；流量切换前完成固定 warmup。
- 记录 startup、warmup、prefill/decode tokens/s、p50/p95/p99、VRAM、RSS、2K/4K context、1h soak 和 restart rollback。

## 非目标

- 不实现 Risk Router、多路径 Event、模型故障降级或过载调度；这些属于 MS-02。
- 不让模型直接生成最终 Incident、Case 决策或动作权限。
- 不实现在线训练、自动 promotion、持续学习或生产权重覆盖。
- 不宣称 capture-level、Scenario、Shadow 或真实环境效果。
- 不为补齐七标签伪造 Scan/DDoS 数据。
- 不在 MiniCPM5-1B 失败后自动换模型并冒充同一 Milestone 成功。
- 不采用多模态、MoE、API-only 或默认输出长思维链的生产候选。
- 不把旧 257,585 行 processed data 或“完整 1 epoch”当作训练目标；全量 run 需独立预算授权。
- 不把免费 Notebook 隧道当生产 SLA；云资源只用于训练和必要评估，默认部署回到本机。
- 不在 MS-01 实现 merge、GGUF、权重量化或第二推理 backend；未来只有新的资源证据和独立决策才能重新打开。
- 不提交 raw dataset、pcap、payload、模型权重、API key 或云端私有路径。

## 稳定接口与计划边界

实施前必须用 CodeGraph 再确认调用路径。当前稳定锚点：

- `services/edge-agent/app/classification_contract.py`：prompt、label、parse/provenance；
- `services/edge-agent/app/classification_model_client.py`：OpenAI-like 调用和错误；
- `services/edge-agent/app/traffic_tokenizer.py`：当前预算估算；
- `services/central-edge-model-service/app/config.py`、`start.sh`：vLLM/adapter 启动；
- `training/adapter_pipeline/`：受控训练/评估 workspace；
- `training/archive/qwen35_lora_trainer.py`：旧 Qwen/多模态耦合 LoRA core 的冻结参考；实施时在当前 workspace 新建通用 causal-LM core，不导入归档代码；
- 当前 core 的 template kwargs/cache identity、stage1 必填和通用保尾截断不满足 MiniCPM gate；实现必须显式补齐，不能只改云命令；
- `docs/contracts/evidence-claims.md`：证据字段与等级；
- `docs/operations/evaluation.md`：报告和 registry 入口。

计划新增或收敛的职责路径：

- `training/adapter_pipeline/dataset.py` 与 `scripts/prepare_dataset.py`：dataset normalization/split/overlap 与 profile manifest；
- `training/adapter_pipeline/serializer.py`：唯一 canonical serializer；train/eval/runtime 只调用它，不复制模板；
- `training/adapter_pipeline/trainer.py`：通用 causal-LM + TRL/PEFT core；不得依赖 `training/archive/`；
- `configs/minicpm5_local_preflight.json`、`minicpm5_a10_pilot.json`、`minicpm5_a10_candidate.json`：immutable profile inputs；旧 0.8B config 不原地改写；
- `scripts/modelscope_train.py`：Notebook preflight、fresh adapter、checkpoint/resume、watchdog 参数转发；
- `model_package.py` 与 `scripts/build_model_package.py`：manifest/schema validation、adapter export、base-cache binding、active/previous pointer 和 runtime config；
- `scripts/evaluate_adapter.py` 与 `evaluation.py`：base/adapter 共用 evaluator、no-think 和资源报告；
- `services/central-edge-model-service`：vLLM 版本/dtype/max-model-len、server-side no-think、package identity、readiness/warmup 和静态 LoRA restart 切换；
- 对应 `tests/training_adapter_pipeline/` 单元/契约测试、immutable reports 与 MS-01 evidence registry。

实现可在不改变职责边界时调整文件名，但不得创建重复 serializer、第二套 label 真源或长期双 trainer。

## 失败、降级与安全

- mapping miss 必须失败或显式 `unmapped`，不得静默变 `Suspicious`。
- 数据 overlap、hash mismatch、lineage 缺失、package 污染或 license 不明时停止训练/晋升。
- GPU OOM、timeout、vLLM incompatibility、NaN、parse regression 和 quota 超门均记失败证据，不反向放宽门。
- A10 run 在 G0、quota owner、exact candidate、持久化/resume 和自动停止机制未就绪时必须拒绝启动。
- 实验输出写新目录；禁止覆盖 `checkpoint-128793`、基础模型、现有 manifest 或 accepted package。
- 模型不可用的生产任务失败语义保持当前行为；本 Milestone 只测量，不偷偷实现 MS-02 降级。
- 原始 payload 只能进入隔离 Reproduction 轨；不得进入 package report、Central 或外部 LLM。

## Approval blocker 与预注册门

转 `approved` 前填入下表，Decision Log 必须记录 owner：

| 项目 | 必填值 |
|---|---|
| exact base | **已固定**：`openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca`、Apache-2.0、原生 template、fresh contract LoRA |
| hardware | **已固定**：ModelScope A10 24GB BF16 LoRA；本机 RTX 4060 8GB/32GB BF16 vLLM + static LoRA；实际驱动/镜像/包锁由 G1/G5 绑定 |
| data gate | profile/hash；rows/training tokens；flow overlap；length/truncation；dataset×label cap |
| budget | G1 wall-clock ≤2h/300 万 token；candidate ≤4h/2000 万 token；GPU-hour 由 G1 实测外推且不得超过显式剩余 quota 的 90%；没有付费备份 |
| quality gate | 相对 0.8B adapter macro-F1 至少 +3pp 且 bootstrap 95% CI 下界 >0；任何训练支持类 recall 不退化超过 2pp；dataset holdout 单列 |
| contract gate | 固定 no-think；contract-ok ≥99.5%，parse failure ≤0.5%，非空 think leakage=0，unsupported 标签不得伪装为已训练 |
| resource gate | A10 pilot 无 OOM/NaN 且强制中断/resume 连续；本机 BF16 context=2K、concurrency=1、VRAM headroom ≥1GB、端到端 p95 ≤25s、1h soak 无崩溃 |
| rollback gate | 5 分钟内恢复上一 accepted/base-only package；`/health`、classification contract 和错误语义全通过 |

任何门必须在 MiniCPM5-1B candidate 结果产生前预注册；不能看结果后修改。

## 实施任务与并行边界

1. **WP0 Evidence correction**：修映射、标签冲突、flow overlap、registry 和测试；产出三个分级 snapshot。
2. **WP1 Serializer alignment**：建立 canonical serializer、field-aware truncation、MiniCPM length audit 和 no-think train/eval/runtime 一致性测试。
3. **WP2 Training harness**：抽取 causal-LM core，接入 TRL assistant-only loss、exact revision、template cache identity、fresh adapter、immutable config、telemetry、checkpoint/resume 和 quota watchdog；有效训练只支持 A10 BF16 LoRA，本机仅有显式授权的 1-step harness smoke。
4. **WP3 Reproduction + baseline**：在固定小 snapshot 复现上游 tokenizer/stage1/task PEFT，并生成 majority/规则、0.8B、MiniCPM base 的质量与资源报告。
5. **WP4 ModelScope A10 pilot**：完成 environment/base/hash preflight；执行 20–50 step smoke 和 50–200 step pilot，验证 BF16、强制中断/resume、contract、吞吐和 quota 外推。
6. **WP5 Bounded candidate run**：G2 owner 放行后只训练 MiniCPM5-1B，一个 candidate、1 epoch/token cap，执行最小消融和公平对照。
7. **WP6 Full-precision ModelPackage**：保存独立 adapter，绑定共享 exact BF16 base cache，升级/锁定 vLLM，落实 no-think、max context、readiness/warmup、本机 benchmark、静态 cutover/restart rollback。
8. **WP7 Validation**：独立 evaluator 审查数据泄漏、quota、报告、本机 BF16 资源、package identity 和回滚；同步 Current Truth、Debt 和 Milestone 状态。

WP0 与 WP2 的测试设计可并行但不得共同写 serializer；WP3 前必须完成 WP0-WP1；WP4 不得早于 WP0-WP3 local gate；WP5 不得早于 G1 实测外推与 G2 owner 放行；ModelScope/A10 不可用时停在 WP4，不自动扩张云平台。

## 验证要求

最低静态/单元门：

```powershell
python -m pytest tests/test_harness_contracts.py -q
python -m pytest tests/training_adapter_pipeline -q
python -m pytest services/edge-agent/tests -q
python -m pytest services/central-edge-model-service/tests -q
git diff --check
```

实现中新增的 dataset、serializer、ModelPackage 和 report schema 测试必须进入 `scripts/test.ps1`。完成声明还需：

```powershell
.\scripts\test.ps1
```

GPU/模型实验命令、环境、exit code、日志摘要、报告 hash 和失败必须记录到 MS-01 Validation；“脚本存在”不等于实验完成。

## 回滚

- 数据修正通过新 snapshot/version 实施，不删除旧 manifest。
- serializer、tokenizer、mapping 或 calibration 任一改变产生新 evidence identity。
- candidate 被拒绝时保留报告，默认部署继续 base-only。
- adapter/vLLM cutover 失败时恢复同一 MiniCPM base-only、上一 accepted package，必要时恢复当前 0.8B accepted baseline；不覆盖工件。
- Current Truth 只晋升实际验证通过的 package/runtime 行为。

## 完成条件

- faithful Reproduction 轨可从固定版本材料重放；
- Adaptation 数据无已知 flow overlap，capture 缺失限制明确；
- 0.8B/MiniCPM5-1B 和简单基线效果/成本对照可复现；
- A10 GPU-hour、quota 使用、pilot 外推、熔断和实际偏差可审计；
- ModelPackage schema、base/adapter hash、serve lock、validator、registry 和 rollback mechanics 通过；
- RTX 4060 8GB 上 BF16 base + static LoRA 的 context、latency、VRAM、readiness、1h soak 和 restart rollback 门通过；
- runtime 继续只消费受限 prediction/provenance，不把模型输出变成安全事实；
- promotion 或 rejection 按预注册门作出，失败证据保留；
- `scripts/test.ps1` 和 MS-01 专项 Validation 通过；
- Current Truth、Evidence Debt 和下一个 Milestone 依赖同步。

## Decision Log

- `2026-08-09`：MS-00 Validation 通过，MS-01 激活。
- `2026-08-09`：adapter 默认禁用；只有 accepted ModelPackage 可显式启用。
- `2026-08-09`：上游行级 95/5 切分已确认；full manifest 可重放，但 DoHBrw mapping 行为污染 `Suspicious`。
- `2026-08-09`：production Adaptation 使用 runtime-aligned、无默认 raw payload 的 canonical serializer；上游 payload 只留隔离 Reproduction 轨。
- `2026-08-09`：用户确认 `openbmb/MiniCPM5-1B@4e9de7a0778dc1c362e983e6858f0e77542cbdca` 为唯一 Adaptation base；D-75 取代固定 7/8B 的 D-32。
- `2026-08-09`：Production 使用终版 checkpoint + fresh single contract LoRA；stage1 只留 Reproduction，adapter 独立保存但绑定 exact base revision。
- `2026-08-09`：曾建议本机 Q4_K_M 量化部署；该建议已被后续 D-76 明确取代，不再构成当前实施要求。
- `2026-08-09`：用户固定所有训练使用 ModelScope A10 24GB BF16 LoRA；本机不做 optimizer step，quota 不足时停止重规划，不自动切付费云。`2026-08-11` 的受控 1-step harness smoke 已局部 supersede 本机零 step 约束。
- `2026-08-09`：D-76 确认本机 RTX 4060 直接部署 exact BF16 base + 独立 LoRA + vLLM；MS-01 不 merge、不生成 GGUF、不量化。
- `2026-08-11`：用户确认 ModelScope A10 24GB 环境并授权 RTX 4060 最小训练验证；G0 采用 1 optimizer step，替代旧“本机 0 step”约束。
- `2026-08-11`：TrafficLLM 仅迁移共享 base + 独立 adapter、领域 serializer、分层抽样；不迁移 ChatGLM tokenizer、P-Tuning v2、raw payload、row-random split 或 20K-step 超参。
- `2026-08-11`：DAPT-2020 因 capture-level APT 标签把普通 DHCP 同时映射 Normal/C2，当前训练 profiles 整体隔离。
- `2026-08-09`：用户确认候选不限 Qwen，但生产候选必须是纯文本，不采用多模态。
- `2026-08-09`：exact base、A10 24GB 和本机 BF16 部署 blocker 已关闭；当时 Spec 保持 `draft`。该状态已由 `2026-08-11` 的批准决定 supersede。
