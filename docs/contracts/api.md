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

POST /api/v1/actions 由 review / investigation loop 按需触发，当前动作包括 `increase_observation` 和 `track_entity`。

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
- `POST /api/v1/cases/{case_id}/review`
- `GET /api/v1/corrections`
- `GET /api/v1/observability/summary`
- `GET /metrics`
- `POST /api/v1/chat`

## 细分契约

- event package：`docs/contracts/event-package.md`
- case collaboration：`docs/contracts/case-collaboration.md`
