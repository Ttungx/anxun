# MiniCPM5-1B adapter pipeline

本目录是唯一受维护的训练实现。`tanwei_traffic` 拥有 canonical observation 和 deterministic view；训练代码只负责准备数据、产生 task-scoped ModelPrediction adapter 和不可变 ModelPackage，不训练 verdict、Signal、confidence 或 rationale。

## 当前产物

- 工程接入对象：USTC `encrypted-malware-traffic/v1`、package id=`minicpm5-1b-ustc-seqcls-v1`。
- Botnet `botnet-family-traffic/v1` 与 DoH `doh-traffic-provenance/v1` 已训练，但仍是研究工件。
- 所有分数均未建立生产校准；完整证据边界由 MS-01 Validation 维护。

## 受维护主链

| 阶段 | 入口 |
| --- | --- |
| 数据 | `prepare_ustc_e0.py` / `prepare_dataset.py`，随后 `audit_ustc_e0.py` 与 `preflight.py` |
| 本地 mechanics | `minicpm5_local_discriminative_smoke.json` + `train_discriminative_adapter.py`，最多 2 steps |
| A10 训练 | `initialize_discriminative_adapter.py`、`train_discriminative_adapter.py` |
| 评估 | `evaluate_discriminative_adapter.py`、`evaluate_baselines.py` |
| 交付 | `build_model_package.py`、`validate_model_package.py` |

训练表示使用 MiniCPM5 原生 no-think prompt 末尾 pooling。`discriminative_adapter.py` 保存 LoRA 与 `score` head；`source_identity.py` 绑定训练源码、配置和 `tanwei_traffic` 身份。

## 保留的兼容工具

- `train_adapter.py`、`evaluate_transformers.py` 和 label-likelihood 工具只用于复核已拒绝的生成式路线，不是新 candidate 入口。
- ModelScope bundle export/verify 与 run receipt 仍用于离线复现和供应链校验。
- `probe_frozen_representations.py` 只保留研究复核能力，不产生 ModelPackage。

## 执行边界

- 本地：RTX 4060 仅做 mechanics；`minicpm5_local_smoke.json` 是旧生成式 smoke，不是质量门。
- 云端：ModelScope A10 24GB。A10 USTC pilot 已结束，不继续凭同源数据调步数。
- 生成式 JSON LoRA 已 no-go；不得运行 blocked candidate，不得把 adapter 结果直接解释为生产安全 verdict。
- 完整云端操作见 `docs/operations/modelscope-a10-training.md`。
