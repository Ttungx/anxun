---
name: ms02-edge-model-runtime-integration
description: 把已接受 MiniCPM5 SEQ_CLS ModelPackage 接入默认关闭的 Edge 旁路
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-02：Edge 模型运行时接入

## 当前状态

[Research Artifact](../research/02-edge-model-runtime-integration.md)已 resolved。[Development Spec](../development/02-edge-model-runtime-integration.md)已 implemented。[Validation](../validation/02-edge-model-runtime-integration.md)已 passed。本 Milestone 于 2026-08-13 关闭。

## 可验证结果

已接受的 MiniCPM5-1B USTC `SEQ_CLS` ModelPackage 能经独立 provider 加载、校验和推理；Edge 能在默认关闭的旁路中取得 ModelPrediction，并以确定性方式转成不参与裁决的 Signal。现有生产检测路径、EventPackageIn v1 和回滚锚点保持不变。

## 依赖

- MS-00 的 Signal/Event、失败和评估契约；
- MS-01 的 package id=`minicpm5-1b-ustc-seqcls-v1` 与资源包络；
- MS-F0 的 runtime reliability 与 artifact identity 基础；
- 当前 Edge `ClassificationModelClient` seam 和本地闭环。

## 范围

- 独立 `SEQ_CLS` provider、包校验、健康检查和类型化预测契约；
- Edge 旁路 client、确定性 ModelPrediction→Signal mapping 与 telemetry；
- 未校准 score、package/model/view identity、延迟和失败 provenance；
- 默认关闭、启动失败隔离、超时、进程级 rollback 和 bounded replay；
- provider/edge 契约、部署和验证文档。

## 非目标

- 不实现 Risk Router、Behavior Aggregator、Novelty/OOD 或 Signal Fusion；
- 不改变 SVM、当前生成式模型、Incident/Event 或 Central wire；
- 不做生产 cutover、canary 或在线自适应；
- 不把未校准 softmax 描述为安全置信度，不从预测直接生成 verdict。

## JIT Research 问题

- package manifest 如何在进程启动前 fail-closed？
- canonical flow view 怎样与训练时 materializer 保持同源？
- 独立 provider 的 timeout、错误和资源状态如何进入旁路记录？
- 如何在不并发挤占本地 GPU 的前提下完成 bounded replay？

## 退出门

- 仅匹配的 immutable ModelPackage 能启动 provider，不匹配时 fail-closed；
- Edge 能旁路调用 provider 并生成确定性的 `shadow_only` Signal；
- score 明确标注 `uncalibrated_softmax` 与 `calibration_status=unestablished`；
- provider disabled、timeout、崩溃和不可达不改变当前检测结果；
- EventPackageIn v1 无 wire 变化，重依赖不进入 edge-agent runtime；
- bounded replay 记录延迟、吞吐、失败和显存，关闭开关即可回滚。

## 风险与回滚

主要风险是把离线分类分数误当生产安全置信度，以及新 provider 侵入当前稳定路径。隔离进程、默认关闭、不可裁决 Signal 和进程级开关共同构成回滚边界。

## 晋升位置

通过后更新 Edge 模型 provider、Signal score 语义、部署和 Validation；多路径路由、融合、场景效果和 cutover 由 MS-03 承接。
