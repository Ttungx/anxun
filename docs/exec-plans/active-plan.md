---
name: active-plan
description: 探微 MS-02 Edge 模型运行时接入入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00、MS-F0、MS-01 已关闭，历史工件见[归档索引](archive/README.md)。MS-01 的效果、ModelPackage、资源与残余限制以 [Validation](validation/01-edge-model-baseline.md) 为准。

[MS-02](roadmaps/02-edge-model-runtime-integration.md)是唯一 active Milestone。[Research](research/02-edge-model-runtime-integration.md)已 resolved，[Development Spec](development/02-edge-model-runtime-integration.md)已批准，允许按工作包实施。旧 MS-02 的多路径闭环已顺延为 [MS-03](roadmaps/03-edge-multipath-runtime.md)。

## 当前门

- 只接入 package id=`minicpm5-1b-ustc-seqcls-v1`，manifest 或内容不一致必须 fail-closed。
- 新判别式 provider 与当前生成式 provider 分离；默认关闭，不能把包路径塞入 CausalLM adapter loader。
- `ModelPrediction -> Signal` 仅保留未校准 softmax、标签和 provenance；Signal 在本阶段 `shadow_only`、无 verdict 权。
- EventPackageIn v1、当前生产检测路径和 Central wire 不变；provider 故障只能影响旁路观测。
- capture/scenario provenance、独立 holdout、校准、abstain、路由、融合与 cutover 顺延至 MS-03 或后续证据阶段。

## 当前实施状态

- WP0: 契约与脚手架 - completed (new service, Dockerfile, main.py, docker-compose.yml)
- WP1: provider - completed (SeqClsModelClient, build function)
- WP2: Edge 旁路 - in progress
- WP3: deployment - completed
- WP4: verification - pending
- WP5: close - pending

## 下一步

从 MS-02 WP2 开始落实 Edge 旁路 client、pure mapper、feature gate、timeout 和本地 shadow record；不接入 verdict/fusion。逐包验证，不越过 bounded replay 直接切换生产流量。

MS-02 Validation 将在 scripts/test.ps1 通过后同步 Current Truth 并前移 active pointer。
