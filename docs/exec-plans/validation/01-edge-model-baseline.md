---
name: ms01-edge-model-baseline-validation
description: MS-01 MiniCPM5-1B 数据、训练、模型包与部署验证记录
type: validation
status: partial
updated_at: 2026-08-12
---

# MS-01 Validation：Edge MiniCPM5-1B 可信模型基线

## 2026-08-11 TrafficLLM 对齐复审后的证据降级

[TrafficLLM Alignment Review](../research/01a-trafficllm-alignment-review.md) 证明当前 G0 仍存在五字段信息坍缩、packet/flow 错配、非双向 canonical group 和上游 train/test flow overlap。故本页既有 G0 结果只证明 data/template/backward/save/reload mechanics，不证明 representation 正确、holdout 独立或模型质量。R1 已接受，初版 Spec 已由 [Development Spec v2](../development/01-edge-model-baseline-v2.md) 取代；G1 A10 pilot 暂停，等待 V2 approval、实现和重新 G0。

## 当前结论

V2 本地 E0～E4 `passed`。证据证明 USTC packet rows 可重建为 bounded canonical flow、proxy-group 三向隔离、shared view parity、no-think task mask、BF16+SDPA、LoRA backward/update/save/reload 在 RTX 4060 上可运行；不证明模型质量、capture isolation、A10 吞吐、candidate 可接受或生产部署通过。

下一门为 G1 ModelScope A10 24GB pilot。本 Validation 仍为 `partial`，adapter 默认禁用。

## 2026-08-12 V2 E0～E4 证据

### 数据与表示

- 输入：USTC upstream train+test 共 50,819 packet rows；历史 `processed_data` 未消费。
- 聚合：10,807 个 proxy flow，跨标签 proxy 冲突=`0`。
- 冻结 snapshot：train=`5,109`、validation=`1,105`、test=`1,080` flows；20 类 USTC ontology。
- split：train/validation/test 三组 overlap 全为 `0`。
- 证据上限：`proxy-group-isolated`；源 JSONL 无 capture id，禁止宣称 capture-isolated。
- identity：dataset + hour bucket + transport stream + unordered endpoints + protocol。
- canonical observation 禁止 IP/MAC、wall-clock、stream id、raw payload/bytes/hex 进入 LLM view；2,000-flow E3 审计通过。
- MiniCPM tokenizer E1：2,000 flows，token min/max=`240/672`、p95=`659`，低于 1,536。

### 任务与 no-think 合同

- task=`encrypted-malware-traffic/v1`；target 只含 `task_id/raw_label/abstain`。
- 20 个允许 label 显式进入 task prompt；不训练 verdict、Signal、confidence、rationale。
- MiniCPM 原生模板要求 `enable_thinking=False`。训练模板把空 `<think></think>` 作为 masked prompt，只对 JSON 与 stop token 计算 loss。
- E2 对 5,109/5,109 train rows 验证 training prompt prefix 与原生 runtime `enable_thinking=False` prefix 字节一致。
- 修复前 base/1-step 输出被 `<think>` 占满；该工件已按 template hash 作废并重建。

### 最终 E4 mechanics

环境：RTX 4060 Laptop、8,585,216,000 bytes，训练环境包锁保持 Torch 2.10.0+cu128、Transformers 5.6.2、PEFT 0.18.1、TRL 1.9.2、Datasets 5.0.1、Accelerate 1.14.0。

| 项 | 实测 |
|---|---:|
| train / validation rows | 20 / 20 |
| optimizer steps | 1 |
| input tokens | 240 |
| train / eval loss | 1.3164 / 0.8753 |
| optimizer + eval runtime | 4.12s |
| end-to-end trainer elapsed | 6.50s |
| peak VRAM | 3,651,108,352 bytes |
| trainable / total params | 11,206,656 / 1,091,839,488 |

loss 只证明有限数值与评估接线，不构成质量结论。

adapter reload/forward 通过：weights SHA-256=`d7dbcfd2d6add868bb1677aa12eb3233be6a6b0418bb9ab58f73749bc456619d`，probe tokens=`212`，logits finite，reload peak VRAM=`2,308,374,016` bytes。

5-row deterministic generation sanity：base contract-ok=`0.8`，1-step adapter contract-ok=`1.0`，二者 accuracy/macro-F1 均为 `0`。这证明 no-think 与 task JSON 路径工作，也证明 1-step 不能产生任务质量；不得把 contract-ok 当分类有效。

### 仓库回归验证

`2026-08-12` 在 revision `676c5bb` dirty worktree：

- 定向：training/shared/container/docs=`107 passed`；Edge=`212 passed`；`git diff --check` 通过。
- `docker compose config --quiet` 通过，Edge 根级 build context 与共享包 COPY 可展开。
- 标准 `scripts/test.ps1` 首次因 service-local pytest 看不到根级 `tanwei_traffic` 失败；增加测试专用 path bootstrap 后重跑 exit `0`。
- 全量：root=`140 passed, 1 skipped`；Central=`306`；Edge=`212`；SVM=`32`；Console backend=`72`；model service=`24`；frontend=`140` 且 production build 通过。
- 仍有既有 Loguru formatter `KeyError: '"timestamp"'` 噪声，不改变 exit code，也不属于模型质量证据。

## G0 数据证据

- profile：`minicpm5_local_smoke`；18 train / 9 eval；标签覆盖 train=`C2:4, Exploit:2, Malware:2, Normal:10`、eval=`C2:2, Exploit:1, Malware:1, Normal:5`；
- train/eval group overlap=`0`；group identity 使用 dataset + hour bucket + transport stream + five-tuple，缺失时退回 sanitized record；
- manifest SHA-256：`2c391638d898b84ad0372e4dca57652210029661f9e73a2380e38a1a76ec4b67`；train/eval 内容 SHA-256=`3fd576f7c23ba41ef7ef4bcb8ca2ea1ca6c2912d2e22b9e89f17b268693bf2ce` / `ebdec49e5de9ce965ee3aaf2af3b887448bd5783a3ebb9a9a51ae17d5790c22b`；
- exact base config SHA-256：`6a6509b646cb3169616c5ffc3196e7ccaf9d4d6bc17b266581d241a31c217714`；
- base 全工件聚合 identity SHA-256：`9c300c9db248e53729701824ec8ba7cf805f999bb3f5451fdcec5622b8d69289`；权重 SHA-256=`7ab8fd86563125929be78aeec8cb3969c7ed2ead3be1ab9d3ec0a9fa69c8660d`；
- training template SHA-256：`55fb141b8083e12721f4933ccfcc92ce79f0833609df3bb4c20b8caf2ec9e71d`；
- token length min/median/max=`168/376/379`，超过 1024=`0`；assistant mask min/max=`25/27`，stop token 已进入 loss mask；相对旧 tshark 全字段表示 median token 减少约 58%；
- 输入只保留线上同构 `ip.len/proto/ports/flags`；gold 不伪造上游不存在的置信度和解释，固定 `confidence=null`、空 rationale/evidence；
- DAPT-2020 隔离：前 148 行内发现同 DHCP broadcast five-tuple 被监督为 Normal 与 C2；无法从 upstream capture-level 标签证明 packet-level C2。

## G0 环境与命令

环境：RTX 4060 Laptop 8188MiB、driver 610.47、Python 3.12.11、Torch 2.10.0+cu128、Transformers 5.6.2、PEFT 0.18.1、TRL 1.9.2、Datasets 5.0.1、Accelerate 1.14.0。

```powershell
& .venv\Scripts\python.exe -m pytest `
  services/edge-agent/tests/test_classification_contract.py `
  services/edge-agent/tests/test_traffic_tokenizer.py `
  tests/training_adapter_pipeline tests/test_training_workspace_docs.py -q

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\prepare_dataset.py `
  --plan training\adapter_pipeline\configs\trafficllm_sources.json `
  --profile training\adapter_pipeline\configs\minicpm5_local_smoke.json `
  --output-dir training\adapter_pipeline\data\minicpm5_local_smoke_canonical

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\preflight.py `
  --profile training\adapter_pipeline\configs\minicpm5_local_smoke.json `
  --prepared-dir training\adapter_pipeline\data\minicpm5_local_smoke_canonical `
  --model-path training\MiniCPM5-1B `
  --report-file training\adapter_pipeline\reports\minicpm5_local_preflight_canonical.json `
  --load-model

& .venvs\train\Scripts\python.exe training\adapter_pipeline\scripts\train_adapter.py `
  --profile training\adapter_pipeline\configs\minicpm5_local_smoke.json `
  --prepared-dir training\adapter_pipeline\data\minicpm5_local_smoke_canonical `
  --model-path training\MiniCPM5-1B `
  --output-dir training\adapter_pipeline\artifacts\minicpm5_local_smoke_canonical `
  --allow-local-optimizer
```

最终验证：专项门 98 passed；根入口 `scripts/test.ps1` exit 0，root 119 passed/1 skipped、Central 306、Edge 210、SVM 32、Console backend 72、model service 24、frontend 140，frontend build 通过。根入口仍打印既有 Loguru formatter `KeyError: '"timestamp"'` 噪声，但未改变 exit code 或测试结果；不将该日志问题算作模型证据。

## G0 训练与 artifact 证据

| 项 | 实测 |
|---|---:|
| optimizer steps | 1 |
| input tokens | 375 |
| train loss | 1.8086447716 |
| grad norm | 5.9560031891 |
| tokens/s | 285.687（短序列启动开销主导，不用于 A10 外推） |
| optimizer runtime | 1.314s |
| end-to-end trainer elapsed | 3.611s |
| peak VRAM | 3,594,120,704 bytes |
| trainable / total params | 11,206,656 / 1,091,839,488 |

独立 adapter 从磁盘重载通过：weights SHA-256=`56efbc8c36cdc5c3532d07e86ed5fde672ccaddf9a15ad3707ed39cb5c9ca076`，target modules 为 q/k/v/o/gate/up/down projection，probe logits 全有限，重载峰值显存 2,290,764,800 bytes。

MiniCPM5-1B base-only no-think 仅在本地 9 条 G0 eval 上作 contract sanity：accuracy=`0.4444`、macro-F1=`0.1333`、contract-ok=`0.7778`、2 条 parse failure、think leakage=`0`。样本过小且按来源限额抽取，只是冻结 evaluator 基线，不是质量结论。

本地 1-step adapter 是丢弃型 harness 产物，不进入 evaluator、ModelPackage 或 production。

## G1 预注册

- hardware：单卡 A10 24GB；BF16、SDPA、gradient checkpointing；
- package lock：Torch 2.10.0+cu128、Transformers 5.6.2、PEFT 0.18.1、TRL 1.9.2、Datasets 5.0.1、Accelerate 1.14.0；
- pilot：100 step、batch 8×accum 2（OOM 时最多两次降为 4×4）、max length 2048、packing false、group-by-length、3 warmup steps、300 万 token/2h hard cap；
- 云端 launcher 只消费冻结 `ustc_e0_local` snapshot，不在 A10 临时重跑旧多数据集 prepare；先做 base evaluation，再训练、adapter evaluation 和 artifact reload；
- 必须回填：真实 GPU/driver/CUDA、持久目录、剩余 quota、dataset/profile/hash、tokens/s、padding ratio、peak VRAM、loss/grad norm、checkpoint 耗时、强制中断/resume 连续性；
- G2：只用 pilot 实测 `remaining_tokens / tokens_per_second` 外推 candidate，预计用时超过 4h、quota 90%、OOM/NaN、resume 不连续或 hash 漂移均为 no-go。

## 未完成

- A10 pilot/candidate；
- 0.8B comparator、规则/majority baseline、冻结 evaluator 与 bootstrap CI；
- contract/no-think/unsupported-label 质量门；
- ModelPackage、下载 hash、RTX 4060 BF16 服务 benchmark、1h soak、cutover/rollback。
