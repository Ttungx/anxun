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
- `EventPackageIn` 使用 `extra=forbid`；禁止字段由[数据边界](../architecture/data-boundary.md)统一定义并递归检查。
- 相同 `event_id` 重复提交返回 `409 EVENT_ID_CONFLICT`，不会重复写入 event 或 timeline。
- `retrieval_handle.available_levels` 当前只允许 `summary_plus`、`evidence_plus`、`correlated_flows`；不提供 raw window。

## Edge assessment provenance

当前 `event.edge_assessment` 保留：

- `llm_raw_label`、`final_label`、`parse_status`；
- `guardrail_candidate`、`guardrail_adjusted`、`final_reason`；
- `evidence_signals` 和 `model_versions`。

解析失败可以触发 fail-closed 的 `Suspicious` 标签，但失败状态和原因仍必须可追溯。

## Edge 本地检测元数据

以下字段属于 Edge 结果 `meta`，不是 `EventPackageIn` wire 的新增字段：

- `meta.observation_ledger`：按 `short_flow`、`svm_negative`、`svm_positive`、`provider_failed` 记账，并记录 `conservation`；
- `meta.route_policy`：记录版本化 `hard-cascade` 策略及其确定性身份；
- `meta.fusion`：只保存 shadow 快照，`admission_eligible=false`。

这些元数据不能把未精判或失败样本改写为 `Normal`，也不表示多路径已经 cutover。

## Training Readiness

correction record 是线上事实库的一部分。

- `training deferred`：自动训练、微调或重训仍是显式后续流程。
- `export reserved`：导出脚本可以生成训练候选数据，但不会自动改变运行时模型。
