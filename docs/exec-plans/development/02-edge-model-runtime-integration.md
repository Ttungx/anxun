---
name: ms02-edge-model-runtime-integration-development
description: MS-02 判别式 ModelPackage 运行时接入实现授权
type: development-spec
status: approved
updated_at: 2026-08-13
---

# MS-02 Development Spec：Edge 模型运行时接入

## Current Implementation Status

- WP0: 契约与脚手架 - completed (new service Dockerfile, main.py with classify endpoint, docker-compose.yml)
- WP1: provider - completed (SeqClsModelClient added, build function in edge-agent/main.py)
- WP2: Edge 旁路 - in progress (client ready, default off)
- WP3: deployment - completed (docker-compose.yml with disabled service)
- WP4: verification - pending (update scripts/test.ps1)
- WP5: close - pending (update Validation, Current Truth)

## Status & Authorization

本 Spec 已于 2026-08-13 获用户授权进入项目工程落实。旧多路径 v1 草案已归档，其 Router/Fusion/Behavior/OOD/cutover 内容不属于本次授权。

本 Spec 已于 2026-08-13 获用户授权进入项目工程落实。旧多路径 v1 草案已[归档](../archive/ms02/development-v1.md)，其 Router/Fusion/Behavior/OOD/cutover 内容不属于本次授权。

## 输入与交付结果

- 唯一目标包：`minicpm5-1b-ustc-seqcls-v1`；manifest/content/base/tokenizer identity 必须逐项验证。
- 新增独立判别式 provider，负责加载 MiniCPM5-1B + PEFT `SEQ_CLS` adapter；不得向 edge-agent 引入 torch/transformers/peft。
- Edge 新增默认关闭的旁路 client，将 provider 响应确定性映射为不可裁决 Signal。
- 完成 package mismatch、disabled、timeout、provider crash 和 bounded replay 验证；关闭开关即恢复当前路径。

## 不变量

- 当前 SVM、生成式模型、Incident/Event、Central 上报和 EventPackageIn v1 行为不变。
- ModelPrediction 只能经版本化纯函数产生 Signal；模型与 provider 不输出 verdict/Incident。
- score 语义固定为 `uncalibrated_softmax`，校准状态固定为 `unestablished`；不得命名为安全置信度或进入阈值裁决。
- Signal 固定 `decision_effect=shadow_only`、`admission_eligible=false`；本阶段没有 benign/malicious cutover。
- provider disabled/unavailable/invalid 不改变当前任务终态，不把缺失预测写成 `Normal`。
- 原始 pcap/payload/raw bytes 不进入 Central；provider 只接收本地 canonical observation。

## 运行时边界

新增 `central-edge-seqcls-service`，与现有 `central-edge-model-service` 分进程、分端点、分 feature gate。前者可持有训练重依赖，后者的 OpenAI-compatible CausalLM 路径不改。

provider API 只暴露：

- `GET /health`：返回 enabled/readiness、package id、manifest digest、device 和加载状态；不回传文件系统 secret。
- `POST /v1/classify`：接收 `tanwei-seqcls-request/v1` 的 task id 与 canonical flow observation；返回 `tanwei-seqcls-prediction/v1` 的 package/view/mapping identity、raw label、全量 label probability、未校准最大分数和 latency。

请求必须有界；unknown schema、缺字段、非有限数、超限 batch 和 package/view mismatch 返回明确 4xx。未就绪、OOM、timeout 和内部推理失败返回明确 5xx/503，不生成正常预测。

Edge 的 `SeqClsModelClient` 实现既有 `ClassificationModelClient` seam，但只由 `ENABLE_SEQCLS_SHADOW=false` 默认开关启用。失败记录允许进入本地 telemetry，不进入安全 verdict。

## ModelPrediction → Signal

mapper 必须是无网络、无时钟依赖的版本化纯函数，输入完全相同时输出相同语义对象。最小字段：

- package id、manifest digest、base/tokenizer/view/mapping version；
- task id、raw label、label probabilities；
- `score_value=<max softmax>`、`score_semantics=uncalibrated_softmax`；
- `calibration_status=unestablished`、`decision_effect=shadow_only`、`admission_eligible=false`；
- provider latency、request id 和 failure/degraded provenance（若有）。

label 到展示名称的映射来自 ModelPackage，不在 prompt 或 Edge 代码中复制第二份可漂移 taxonomy。未知 label 或非有限 score 必须拒绝 mapping。

## 工作包

1. WP0 契约与脚手架：冻结 API schema、mapping schema、环境变量、端口、readiness 与 package mount；先写失败契约测试。
2. WP1 provider：实现启动前 package verifier、同源 materializer、批量推理、健康状态和资源/错误观测。
3. WP2 Edge 旁路：实现 `SeqClsModelClient`、纯 mapper、feature gate、timeout 和本地 shadow record；不接入 verdict/fusion。
4. WP3 部署：增加独立 service/profile、只读 package mount、GPU/CPU smoke 配置与停止/回滚说明；默认 Compose 不启动该服务。
5. WP4 验证：完成 contract/unit/integration 测试和固定小样本 bounded replay；记录 load、p50/p95/p99、吞吐、显存、失败率和现有结果一致性。
6. WP5 关闭：写 Validation，更新 Current Truth、部署、契约和债务；只有退出门全过才把 active pointer 前移到 MS-03。

## 验证与回滚

- package：有效包可加载；任一 digest/identity/mapping 漂移均 fail-closed。
- provider：schema、batch bound、有限数、确定性、健康状态、OOM/timeout/crash 路径均有测试。
- Edge：开关默认 false；启用旁路前后原检测结果与 EventPackageIn v1 相同；provider failure 不改变任务终态。
- replay：固定输入与 manifest 可重放，统计不得超出实际样本；p99 只作为本机 bounded 数据，不写生产 SLO。
- 依赖：edge-agent 镜像/运行依赖不得出现 torch/transformers/peft/pandas。
- 完成前运行服务级测试、文档合同、Compose 配置检查和 `scripts/test.ps1`。

回滚是停止/禁用 `central-edge-seqcls-service` 并恢复 `ENABLE_SEQCLS_SHADOW=false`；不得覆盖或删除 ModelPackage，也不要求迁移 Central 数据。

## 完成边界

本 Spec 的 `approved` 只授权上述旁路接入。即使 bounded replay 全绿，也不能声明生产效果提升、已校准、已启用 adapter 或 MS-03 多路径闭环完成；这些结论需要后续 Scenario/Shadow 证据与新的 Development Spec。
