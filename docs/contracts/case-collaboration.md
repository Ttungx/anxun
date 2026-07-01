# Case Collaboration 契约

## Case Summary

```json
{
  "case_id": "case-001",
  "primary_event_id": "event-001",
  "status": "new|resolved|merged|needs_human_review",
  "priority": "low|medium|high|critical",
  "edge_ids": ["edge1"],
  "opened_at": "2026-07-01T10:00:00Z",
  "updated_at": "2026-07-01T10:01:00Z",
  "final_label": null,
  "final_confidence": null,
  "resolution_reason": null
}
```

## Correlation Summary

```json
{
  "case_id": "case-001",
  "event_count": 2,
  "edge_count": 2,
  "edge_ids": ["edge1", "edge2"],
  "label_counts": {"C2": 2},
  "cross_edge_signal_count": 2,
  "cross_edge_signals": [
    {
      "signal_type": "shared_ioc",
      "signal_key": "ioc",
      "signal_value": "dns:bad.example",
      "edge_ids": ["edge1", "edge2"],
      "event_ids": ["event-001", "event-002"],
      "source_paths": ["event.lightweight_evidence.iocs[]"]
    }
  ]
}
```

## Review

```json
{
  "case_id": "case-001",
  "decision": "confirm|correct|request_more_context",
  "final_label": "C2",
  "final_confidence": 0.93,
  "reason": "Cross-event signals indicate periodic C2 behavior.",
  "context": {
    "review_scope": "cross_edge",
    "correlated_edge_ids": ["edge1", "edge2"],
    "signal_count": 2
  }
}
```

## Timeline / Action 示例

```json
{
  "timeline": [
    {
      "entry_type": "edge_action_dispatched",
      "payload": {
        "action_type": "increase_observation",
        "edge_id": "edge1",
        "event_id": "event-001"
      }
    },
    {
      "entry_type": "case_reviewed",
      "payload": {
        "decision": "correct",
        "final_label": "C2",
        "final_confidence": 0.93,
        "resolution_reason": "Cross-event signals indicate periodic C2 behavior."
      }
    }
  ],
  "review": {
    "decision": "request_more_context",
    "reason": "edge_signal_low",
    "review_scope": "single_case"
  }
}
```
