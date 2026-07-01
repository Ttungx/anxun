# Event Package 契约

`POST /api/v1/events` 是 edge 到 central 的主协作契约。

## Shape

```json
{
  "edge_id": "edge1",
  "event_id": "event-001",
  "flow_id": "flow-001",
  "session_id": "session-001",
  "case_id": null,
  "source": "edge-agent",
  "reported_at": "2026-07-01T10:00:00Z",
  "event": {
    "identity": {},
    "flow_summary": {},
    "edge_assessment": {},
    "lightweight_evidence": {},
    "local_context": {},
    "retrieval_handle": {
      "evidence_id": "evidence-001",
      "available_levels": ["summary_plus", "evidence_plus", "correlated_flows"]
    }
  }
}
```

## Ingest 行为

- 有合法 `case_id` 时挂入指定 case。
- 无 `case_id` 时，central 根据结构化信号决定新建、attach 或 merge。
- 每次 ingest 写入 timeline，并记录 assignment/correlation 审计信息。
- forbidden-field 命中时拒绝请求。

## Training Readiness

correction record 是线上事实库的一部分。

- `training deferred`：自动训练、微调或重训仍是显式后续流程。
- `export reserved`：导出脚本可以生成训练候选数据，但不会自动改变运行时模型。
