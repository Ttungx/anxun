---
name: ms02-edge-model-runtime-integration-development
description: MS-02 判别式 ModelPackage 运行时接入实现授权
type: development-spec
status: implemented
updated_at: 2026-08-13
---

# MS-02 Development Spec：Edge 模型运行时接入

本 Spec 已于 2026-08-13 获用户授权进入项目工程落实。旧多路径 v1 草案已[归档](../archive/ms02/development-v1.md)，其 Router/Fusion/Behavior/OOD/cutover 内容不属于本次授权。

## 输入与交付结果

- 唯一目标包：`minicpm5-1b-ustc-seqcls-v1`；manifest/content/base/tokenizer identity 必须逐项验证。
- 新增独立判别式 provider，负责加载 MiniCPM5-1B + PEFT `SEQ_CLS` adapter；不得向 edge-agent 引入 torch/transformers/peft。
- Edge 新增默认关闭的旁路 client，将 provider 响应确定性映射为不可裁决 Signal。
- 完成 package mismatch、disabled、timeout、provider crash 和 bounded replay 验证；关闭开关即恢复当前路径。

## 不变量

- 当前 SVM、生成式模型、Incident/Event、Central 上报和 EventPackageIn v1 行为不变。
- ModelPrediction 只能经版本化纯函数产生 Signal；模型与 provider 不输出 verdict/Incident。
- score 语义固定为 `uncalibrated_softmax`，校准状态固定为 `unestablished`。
- Signal 固定 `decision_effect=shadow_only`、`admission_eligible=false`。
- provider disabled/unavailable/invalid 不改变当前任务终态，不把缺失预测写成 `Normal`。
- 原始 pcap/payload/raw bytes 不进入 Central；provider 只接收本地 canonical observation。

## 运行时边界

新增 `central-edge-seqcls-service`，与现有 `central-edge-model-service` 分进程、分端点、分 feature gate。默认 Compose profile 不启动该服务。`SEQCLS_LOAD_WEIGHTS=false` 时只做包校验与契约，不加载权重。

## 工作包

1. WP0 契约与脚手架：完成。
2. WP1 provider：完成 package verifier、同源 materializer、健康状态和 stub/optional torch 引擎。
3. WP2 Edge 旁路：完成 `SeqClsModelClient`、纯 mapper、`ENABLE_SEQCLS_SHADOW`。
4. WP3 部署：完成独立 profile 与回滚说明。
5. WP4 验证：契约/单元/stub replay；全量入口见 Validation。
6. WP5 关闭：Validation 通过后同步 Current Truth 并前移 pointer。

## 回滚

停止/禁用 `central-edge-seqcls-service` 并保持 `ENABLE_SEQCLS_SHADOW=false`。不得覆盖或删除 ModelPackage。
