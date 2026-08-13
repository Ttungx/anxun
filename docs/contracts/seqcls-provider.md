# SEQ_CLS provider 契约

本文件描述已实现的判别式旁路契约，不是生产裁决 schema。

## 端点

- `GET /health`
- `POST /v1/classify`

服务名：`central-edge-seqcls-service`。默认 Compose 不启动；`--profile seqcls` 才创建容器。

## 请求 `tanwei-seqcls-request/v1`

```json
{
  "schema_version": "tanwei-seqcls-request/v1",
  "task_id": "encrypted-malware-traffic/v1",
  "request_id": "optional",
  "observation": {}
}
```

`observation` 必须是 `tanwei.flow-observation/v2`。unknown schema、缺字段、非有限数、超限 batch 返回 4xx。

## 响应 `tanwei-seqcls-prediction/v1`

返回 package/view/mapping identity、raw label、全量 label probability、`score_semantics=uncalibrated_softmax`、`calibration_status=unestablished` 和 latency。不返回 verdict。

未就绪、包校验失败、权重未加载或推理失败返回 5xx/503。

## Signal mapping `tanwei-seqcls-signal/v1`

Edge 用无网络纯函数把预测映射为 Signal：`decision_effect=shadow_only`、`admission_eligible=false`。未知 label 或非有限 score 拒绝 mapping。

## 开关

- 包：`default_enabled=false`、`production_claim=false`
- Edge：`ENABLE_SEQCLS_SHADOW=false`
- 服务：`SEQCLS_LOAD_WEIGHTS=false`
