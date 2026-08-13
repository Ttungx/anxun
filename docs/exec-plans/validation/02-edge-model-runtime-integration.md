---
name: ms02-edge-model-runtime-integration-validation
description: MS-02 SEQ_CLS 旁路接入与隔离证据
type: validation
status: passed
updated_at: 2026-08-13
---

# MS-02 Validation

`scripts/test.ps1` 于 2026-08-13 通过。证据等级是契约与隔离，不是生产效果。

## 已实现

- 独立 `central-edge-seqcls-service`：`GET /health`、`POST /v1/classify`。
- 启动前 package verifier：package id、manifest/content hash、SEQ_CLS task type、default-disabled、CausalLM 不兼容。
- 同源 materializer：`tanwei.flow-observation/v2` → `tanwei.llm-render/v1`。
- Edge `SeqClsModelClient` + 纯 mapper；`ENABLE_SEQCLS_SHADOW=false`。
- Compose `profiles: [seqcls]`，默认不启动。
- stub bounded replay 记录确定性与失败率；不声明生产 p99。

## 证据等级

`Mechanics-Only` / 契约与隔离。真实 GPU 权重加载与现场时延仍是 Evidence Debt，交给后续 Scenario/Shadow。

## 非声明

- 未校准 softmax 不是安全置信度。
- 未启用 adapter，未做 cutover。
- 未改变 EventPackageIn v1。
