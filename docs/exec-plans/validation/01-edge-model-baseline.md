---
name: minicpm5-ustc-model-package-evidence
description: MiniCPM5-1B USTC SEQ_CLS immutable ModelPackage 的稳定证据引用
type: validation
status: passed
updated_at: 2026-08-14
---

# MiniCPM5-1B USTC ModelPackage Evidence

本文件因不可变 package manifest 的 `evidence_refs` 直接引用而保留。

- package id：`minicpm5-1b-ustc-seqcls-v1`；promotion=`accepted_offline_challenger`；默认关闭。
- adapter SHA-256：`e7567f3ecf74eab2894a437ff0af3baa6b2773017cc8ce51dff469764f326c2a`。
- manifest SHA-256：`02a8c7f0e7c87a88674651928b66051211aacf00073de5b26b4e02adc6a03e9a`；13 项内容校验通过。
- same-source proxy-group-isolated test：accuracy=`0.8593`、macro-F1=`0.8456`、benign FPR=`0.0252`。
- RTX 4060 Laptop BF16：load=`1.486s`，batch=8，p50/p95=`650.288/683.871ms`，吞吐=`12.168 flows/s`，峰值显存=`2,201,978,880 bytes`。

证据等级仅为 `Method-Reproduced`。没有 capture-isolated、external holdout、真实网络、校准、production p99 或 cutover 证据；生成式 LoRA、Botnet 和 DoH 结果不构成本 package 的生产声明。
