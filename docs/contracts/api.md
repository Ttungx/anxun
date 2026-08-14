# API 索引

## Console API

- `POST /api/detect`
- `POST /api/detect-demo`
- `GET /api/status/{task_id}`
- `GET /api/result/{task_id}`
- `GET /api/edges`
- `GET /api/cases`
- `GET /api/cases/{case_id}`
- `POST /api/cases/{case_id}/review`
- `GET /api/corrections`
- `GET /api/observability/summary`
- `POST /api/chat`

Status stage enum:

```json
{
  "stage": "pending|packet_intake|flow_sketch|flow_reconstruction|svm_prefilter|windowed_reassembly|deep_analysis|archive_report|completed|failed"
}
```

## Edge API

- `POST /api/detect`
- `GET /api/status/{task_id}`
- `GET /api/result/{task_id}`
- `DELETE /api/task/{task_id}`
- `GET /api/tasks/active`
- `GET /api/v1/events/{event_id}/context`
- `POST /api/v1/actions`

POST /api/v1/actions 由 review / investigation loop 按需触发；Central 可派发集合与 Edge 支持集合见 [case collaboration](case-collaboration.md)。

## Central API

- `POST /api/v1/events`
- `POST /api/v1/reports`
- `GET /api/v1/edges`
- `GET /api/v1/edges/{edge_id}/reports`
- `GET /api/v1/edges/{edge_id}/reports/latest`
- `POST /api/v1/edges/{edge_id}/analyze`
- `POST /api/v1/network/analyze`
- `GET /api/v1/cases`
- `GET /api/v1/cases/{case_id}`
- `GET /api/v1/cases/{case_id}/timeline`
- `GET /api/v1/cases/{case_id}/jit-context`（`CENTRAL_CONTEXT_SHADOW_ENABLED` 默认关闭；关闭时 404 `CONTEXT_SHADOW_DISABLED`；不替换裁决载荷）
- `GET /api/v1/cases/{case_id}/actions`
- `POST /api/v1/cases/{case_id}/actions/{action_id}/ack`
- `POST /api/v1/cases/{case_id}/review`
- `GET /api/v1/corrections`
- `GET /api/v1/observability/summary`
- `GET /metrics`
- `POST /api/v1/chat`

JIT Context item 至少携带稳定引用、`trust`、`sensitivity`、`completeness`；因权限或预算省略的内容标记为 `restricted`。sealed frame 的内容哈希排除 `created_at`，相同 store 内容可重建相同身份。该端点只读，不写 Case store。

Case review 在 `CENTRAL_DOMAIN_POLICY_ENFORCE=true` 且 Policy deny 时返回 `DOMAIN_POLICY_DENIED`；HTTP 与 agent 路径必须检查 `DomainResult.ok`，拒绝时不得写 Case、timeline 或 correction。

## SEQ_CLS provider

- `GET /health`
- `POST /v1/classify`

默认不启动。契约见 [seqcls-provider](seqcls-provider.md)。

## 细分契约

- event package：`docs/contracts/event-package.md`
- case collaboration：`docs/contracts/case-collaboration.md`
- SEQ_CLS provider：`docs/contracts/seqcls-provider.md`

`/api/v1/chat` 在 External LLM 未配置时返回 `503 EXTERNAL_LLM_NOT_CONFIGURED`，不伪造正常研判结论。External LLM 出境字段和大小见[数据边界](../architecture/data-boundary.md)。
