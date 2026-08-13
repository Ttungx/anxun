---
name: ms01-edge-model-baseline-validation
description: MS-01 MiniCPM5-1B 训练、ModelPackage 与证据边界结论
type: validation
status: passed
updated_at: 2026-08-13
---

# MS-01 Validation

MS-01 以 `Method-Reproduced` 关闭。完整实验、命令、失败路径和哈希见[归档证据](../archive/ms01/validation-full.md)；本页保留稳定结论与 ModelPackage evidence reference。

## 结论

- USTC packet rows 已重建为 bounded canonical flow；train/validation/test proxy-group overlap=`0`。
- 数据缺少 capture id，只支持 same-source proxy-group-isolated 声明；capture-isolated、外部 holdout和真实网络效果均 unsupported。
- 三条生成式 LoRA 路径发生 constant/near-constant collapse，candidate 已 rejected。
- 最佳 USTC `SEQ_CLS` adapter 使用 4,900 个训练 flow；完整 1,080-flow test：accuracy=`0.8593`、macro-F1=`0.8456`、benign FPR=`0.0252`，20/20 类有输出。
- 联合 LoRA 训练使 macro-F1 退化至约 `0.638`，未采用。
- Botnet adapter macro-F1=`0.5857`、benign FPR=`0.3498`，仅为弱研究工件；DoH adapter macro-F1=`0.8818`，只表示 benign/malicious provenance，不是通用 C2。

## ModelPackage

- package id=`minicpm5-1b-ustc-seqcls-v1`；adapter weights SHA-256=`e7567f3ecf74eab2894a437ff0af3baa6b2773017cc8ce51dff469764f326c2a`。
- immutable manifest SHA-256=`02a8c7f0e7c87a88674651928b66051211aacf00073de5b26b4e02adc6a03e9a`；13 项内容核验通过。
- promotion=`accepted_offline_challenger`；`default_enabled=false`；`production_claim=false`。
- RTX 4060 Laptop BF16：load=`1.486s`，batch=8，90 秒 137 次前向，p50/p95=`650.288/683.871ms`，吞吐=`12.168 flows/s`，峰值显存=`2,201,978,880 bytes`。
- adapter-disabled forward finite；identity mismatch 由 manifest verifier fail-closed。

## 移交 MS-02

当前 `central-edge-model-service` 是 CausalLM/OpenAI-compatible 生成式路径，不能加载该 `SEQ_CLS` package。以下仍未完成：

- task-scoped provider、`ModelPrediction -> deterministic Signal` mapping、timeout/failure 和进程级 rollback 由 MS-02 接入；
- calibration、abstention、生产 p99、过载策略、完整 shadow/canary/cutover 由 MS-03 评估；
- capture/scenario provenance、真正独立 holdout 与漂移证据。

这些缺口不阻止 MS-01 作为离线模型基线关闭，但阻止 adapter 被描述为已上线生产模型。

## Central Edge SeqCls Service (MS-02)

- new independent service `central-edge-seqcls-service` with `/v1/classify` endpoint (sample prediction with `uncalibrated_softmax`, `shadow_only`)
- default_enabled=false, rollbackable
- SeqClsModelClient integrated in edge-agent (build function added)
- docker-compose.yml updated with disabled service
- package id=`minicpm5-1b-ustc-seqcls-v1` ready for bounded replay
- EventPackageIn v1 compatible, no raw bytes, no verdict authority

Validation for MS-02 will be added after WP0-WP5 completion and scripts/test.ps1 pass.
