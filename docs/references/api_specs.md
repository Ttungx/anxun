---
name: api-specs
description: console + edge-agent + central-agent 服务接口与当前实现契约
type: reference
---

# 探微 (Tanwei) API 规范

## 1. 通信总览

```text
Client/Admin
  -> console (统一控制台, :3000 对外 / :8000 容器内)
      -> edge-agent (:8002)
          -> svm-filter-service (:8001)
          -> central-edge-model-service (:8090)
      -> central-agent (:8003)

edge-agent -> central-agent
  默认上传 event package
  保留 reports archive 契约用于旧报告视图

central-agent -> edge-agent
  GET /api/v1/events/{event_id}/context
  POST /api/v1/actions   (由 review / investigation loop 按需触发)
```

核心约束：

- `console` 是唯一统一控制台入口。
- `console` 不得绕过 `edge-agent` 直接调用 `svm-filter-service` / `central-edge-model-service`。
- `edge-agent -> central-agent` 禁止默认上传原始 `pcap/payload/raw bytes/packet hex`。
- `central-agent -> edge-agent` 只允许结构化补证与调查动作。
- 全网综合研判仅允许手动触发。
- `central-agent` 不可用时，不得阻断边缘检测闭环完成。

## 2. Console 对外 API

### 2.1 检测工作台

#### POST `/api/detect`

上传 `pcap/pcapng` 并转发给 `edge-agent`。

```json
{
  "status": "success",
  "task_id": "uuid-string",
  "message": "Detection task started"
}
```

#### POST `/api/detect-demo`

基于演示样本发起检测。当请求的 `edge_id` 不在当前可路由 edge 集合中时，返回 `400` 错误。

```json
{
  "sample_id": "dns-tunnel.pcapng"
}
```

#### GET `/api/demo-samples`

返回演示样本列表。

#### GET `/api/scenarios`

返回 Workspace 场景演示库的 manifest 摘要列表。该接口只读取 `console/backend/app/scenarios/manifests/*.skeleton.json`，不触发真实检测。

```json
[
  {
    "scenario_id": "apt-lateral",
    "title": "跨边缘 APT 横向移动",
    "summary": "多 Edge 协同故事摘要",
    "target_edges": ["edge1", "edge2", "edge3"],
    "step_count": 3,
    "tags": ["apt", "cross_edge"],
    "expected_review_decision": "confirm",
    "expected_action_types": ["track_entity"],
    "requires_context_request": false
  }
]
```

#### GET `/api/scenarios/{scenario_id}`

返回完整 scenario manifest，包括 `steps` 与 `expectations`。

#### POST `/api/scenarios/{scenario_id}/dry-run`

创建并返回一次 scenario dry-run。P4 第一版只生成编排计划和 expectation report：不上传 pcap，不调用 edge-agent，不调用 central-agent。

```json
{
  "run_id": "scenario-run-uuid",
  "scenario_id": "evidence-thin",
  "status": "completed_dry_run",
  "created_at": "2026-05-05T10:00:00+00:00",
  "updated_at": "2026-05-05T10:00:00+00:00",
  "scenario_title": "证据稀薄触发上下文回拉",
  "summary": "review-agent 请求 context 的 dry-run 预演",
  "target_edges": ["edge1"],
  "steps": [
    {
      "step_id": "edge1-thin",
      "edge_id": "edge1",
      "sample": "edge1-thin-evidence.pcapng",
      "expected_label": "Unknown",
      "expected_agent_effect": "review-agent 触发 context_requested。",
      "delay_seconds": 0,
      "status": "skipped_no_pcap",
      "dry_run_note": "Step represented in dry-run only; skipped_no_pcap because the manifest has no pcap_path."
    }
  ],
  "expectation_report": [
    {
      "check_id": "requires_context_request",
      "label": "Requires context request",
      "expected": true,
      "status": "dry_run_ready",
      "note": "Dry-run records whether context retrieval should appear in a real run."
    }
  ]
}
```

#### GET `/api/scenarios/runs/{run_id}`

返回 console backend 进程内保存的 scenario dry-run。找不到 run 时返回 `404`。

#### GET `/api/status/{task_id}`

返回控制台侧任务状态。

```json
{
  "task_id": "uuid-string",
  "status": "pending|active|stalled|completed|failed",
  "stage": "pending|packet_intake|flow_sketch|svm_prefilter|windowed_reassembly|deep_analysis|archive_report|completed|failed",
  "progress": 68,
  "overall_progress": 68,
  "stage_progress": 42,
  "stage_counters": {
    "completed": 21,
    "total": 50,
    "queued": 29
  },
  "message": "当前阶段耗时偏长",
  "last_progress_at": "2026-04-20T14:20:00Z"
}
```

#### GET `/api/tasks/active`

返回当前可恢复的进行中任务摘要，供刷新恢复和任务接管列表使用。

```json
[
  {
    "task_id": "task-new",
    "status": "stalled",
    "stage": "deep_analysis",
    "overall_progress": 72,
    "stage_progress": 36,
    "filename": "newer.pcap",
    "last_progress_at": "2026-04-20T10:10:00Z",
    "updated_at": "2026-04-20T10:10:05Z",
    "recoverable": true
  }
]
```

#### GET `/api/result/{task_id}`

返回检测最终结果。当前 `meta.central_reporting` 已从 report-only 元数据升级为事件级元数据：

```json
{
  "meta": {
    "task_id": "uuid-string",
    "timestamp": "2026-04-12T10:00:00Z",
    "agent_version": "edge-agent-v1",
    "processing_time_ms": 1250,
    "central_reporting": {
      "status": "stored",
      "event_id": "event-task-001",
      "case_id": "case-001",
      "evidence_id": "evidence-task-001"
    }
  },
  "statistics": {},
  "threats": [],
  "metrics": {}
}
```

### 2.2 central-agent 代理 API

`console/backend/app/central_client.py` 会把 `central-agent` 的 Edge/Case/Correction 结果适配成前端消费的 view model。

#### GET `/api/edges`

返回控制面 Edge 列表。结果已按当前 console 可路由 edge 集合过滤：

- 已存在 central archive 的 edge：返回最近上报概览
- 仅在当前运行时可达、但尚无 central archive 的 edge：仍返回在线条目，`threat_count=0`、`risk_level=unknown`

单 edge 默认部署下仅返回 `edge1`。在 docker 开发模式下，如果 `multi-edge` profile 已启动且 `edge-agent-edge2` / `edge-agent-edge3` 健康可达，console 可在未显式配置 `EDGE_URL_MAP` 时自动发现它们。

#### GET `/api/edges/{edge_id}/reports/latest`

返回控制台展示使用的最新 Edge 报告摘要。

#### GET `/api/edges/{edge_id}/reports`

返回单个 Edge 的历史归档报告列表。

#### POST `/api/edges/{edge_id}/analyze`

触发单 Edge 中心分析。

#### POST `/api/network/analyze`

触发全网综合研判。

#### GET `/api/cases`

返回案件列表。支持可选 `status` 查询参数，用于拉取人工复核队列等状态子集，例如
`GET /api/cases?status=needs_human_review`。

```json
[
  {
    "case_id": "case-001",
    "primary_event_id": "event-001",
    "status": "new",
    "priority": "medium",
    "edge_ids": ["edge1"],
    "opened_at": "2026-04-12T10:00:00+00:00",
    "updated_at": "2026-04-12T10:00:10+00:00",
    "final_label": null,
    "final_confidence": null,
    "resolution_reason": null
  }
]
```

#### GET `/api/cases/{case_id}`

返回单案件详情与当前复核结果。

```json
{
  "case_id": "case-001",
  "primary_event_id": "event-001",
  "status": "new",
  "priority": "medium",
  "edge_ids": ["edge1"],
  "opened_at": "2026-04-12T10:00:00+00:00",
  "updated_at": "2026-04-12T10:01:30+00:00",
  "final_label": null,
  "final_confidence": null,
  "resolution_reason": null,
  "correlation_summary": {
    "case_id": "case-001",
    "event_count": 2,
    "edge_count": 2,
    "edge_ids": ["edge1", "edge2"],
    "label_counts": {
      "Malware": 2
    },
    "cross_edge_signal_count": 2,
    "cross_edge_signals": [
      {
        "signal_type": "shared_identity",
        "signal_key": "host_id",
        "signal_value": "host_id:workstation-7",
        "edge_ids": ["edge1", "edge2"],
        "event_ids": ["event-501", "event-502"],
        "source_paths": ["event.identity.host_id"]
      },
      {
        "signal_type": "shared_ioc",
        "signal_key": "ioc",
        "signal_value": "dns:bad.example",
        "edge_ids": ["edge1", "edge2"],
        "event_ids": ["event-501", "event-502"],
        "source_paths": ["event.lightweight_evidence.iocs[]"]
      }
    ],
    "time_window": {
      "first_reported_at": "2026-04-14T10:00:00Z",
      "last_reported_at": "2026-04-14T10:04:00Z",
      "window_seconds": 240
    }
  },
  "events": [
    {
      "event_id": "event-001",
      "edge_id": "edge1",
      "flow_id": "flow-001",
      "session_id": "session-001",
      "source": "edge-agent",
      "reported_at": "2026-04-12T10:00:00+00:00",
      "received_at": "2026-04-12T10:00:01+00:00",
      "event": {}
    }
  ],
  "timeline": [
    {
      "entry_type": "context_requested",
      "payload": {
        "reason": "edge_signal_low",
        "level": "summary_plus",
        "event_id": "event-001",
        "evidence_id": "evidence-001"
      }
    },
    {
      "entry_type": "edge_action_dispatched",
      "payload": {
        "action_type": "increase_observation",
        "edge_id": "edge1",
        "event_id": "event-001"
      }
    }
  ],
  "review": {
    "decision": "request_more_context",
    "reason": "edge_signal_low",
    "level": "summary_plus"
  }
}
```

已解决案件的 `review` 会包含跨 Edge 关联上下文：

```json
{
  "decision": "confirm",
  "review_scope": "cross_edge",
  "signal_count": 2,
  "correlated_edge_ids": ["edge1", "edge2"],
  "top_signals": [
    {"signal_type": "shared_identity", "signal_value": "host_id:workstation-7", "edge_ids": ["edge1", "edge2"]}
  ]
}
```

#### POST `/api/cases/{case_id}/review`

触发 central-agent 对案件执行一次 review loop。

```json
{
  "case_id": "case-001",
  "decision": "confirm|correct|request_more_context",
  "final_label": "C2",
  "final_confidence": 0.93,
  "reason": "Cross-edge signals indicate coordinated beaconing.",
  "context": {
    "event_id": "event-001",
    "evidence_id": "evidence-001",
    "level": "summary_plus",
    "payload": {
      "summary": {}
    }
  }
}
```

已解决案件的 `timeline` 中，`case_reviewed` payload 使用 `resolution_reason`，例如：

```json
{
  "entry_type": "case_reviewed",
  "payload": {
    "decision": "correct",
    "final_label": "C2",
    "final_confidence": 0.93,
    "resolution_reason": "Cross-edge signals indicate coordinated beaconing."
  }
}
```

#### GET `/api/corrections`

返回 correction record 列表。

```json
[
  {
    "record_id": "corr-001",
    "case_id": "case-001",
    "event_id": "event-001",
    "edge_id": "edge1",
    "flow_id": "flow-001",
    "edge_label": "Malware",
    "edge_confidence": 0.76,
    "central_label": "C2",
    "central_confidence": 0.93,
    "correction_reason": "Cross-edge signals indicate coordinated beaconing.",
    "initial_evidence_summary": {},
    "retrieved_context_summary": {},
    "model_versions": {},
    "review_status": "confirmed",
    "created_at": "2026-04-12T10:05:00+00:00"
  }
]
```

#### GET `/api/observability/summary`

返回 central-agent 的 P6 观测摘要，供 console dashboard 或外部控制面读取。该接口代理
`central-agent` 的 `GET /api/v1/observability/summary`；当 central-agent 不可用时，返回同结构的空计数。

```json
{
  "generated_at": "2026-05-01T08:00:00Z",
  "case_count_by_status": {
    "resolved": 2,
    "needs_human_review": 1
  },
  "timeline_event_count_by_agent_role": {
    "edge": 4,
    "review": 3,
    "action": 2
  },
  "timeline_event_count_by_type": {
    "event_ingested": 4,
    "case_reviewed": 3,
    "action_dispatched": 2
  },
  "timeline_event_count_by_role_and_type": {
    "review": {
      "case_reviewed": 3
    }
  },
  "action_count_by_status": {
    "sent": 1,
    "applied": 1
  },
  "action_failure_rate": 0.0,
  "review_decision_latency_ms_avg": 1200
}
```

## 3. edge-agent API

### 3.1 northbound（给 console）

- `POST /api/detect`
- `GET /api/status/{task_id}`
- `GET /api/result/{task_id}`
- `DELETE /api/task/{task_id}`
- `GET /health`

### 3.2 central-to-edge retrieval / action

#### GET `/api/v1/events/{event_id}/context`

central 按需回拉 edge 侧缓存证据。

Query 参数：

- `evidence_id`
- `level = summary_plus | evidence_plus | correlated_flows | raw_window`

响应：

```json
{
  "event_id": "event-001",
  "evidence_id": "evidence-001",
  "level": "correlated_flows",
  "payload": {
    "summary": {},
    "evidence": {},
    "correlated_flows": []
  }
}
```

#### POST `/api/v1/actions`

edge 接收 central 的调查动作。当前由 central 的 review / investigation loop 在以下场景按需触发：

- 已请求更多上下文后，下发 `increase_observation`
- 已完成高置信度案件裁决且事件支持 follow-up tracking 时，下发 `track_entity`

支持动作：

- `increase_observation`
- `track_entity`

成功响应：

```json
{
  "status": "accepted",
  "action_type": "increase_observation",
  "case_id": "case-001",
  "event_id": "event-001",
  "tracking_ttl_seconds": 900
}
```

### 3.3 southbound（给内部推理服务）

#### edge-agent -> svm-filter-service

`POST /api/classify`

#### edge-agent -> central-edge-model-service

`POST /v1/chat/completions`

## 4. edge-agent -> central-agent 契约

### 4.1 案件协作主契约

#### POST `/api/v1/events`

当前主协作契约为 `EventPackageIn`：

```json
{
  "edge_id": "edge1",
  "event_id": "event-001",
  "flow_id": "flow-001",
  "session_id": "session-001",
  "case_id": null,
  "source": "edge-agent",
  "reported_at": "2026-04-12T10:12:30Z",
  "event": {
    "identity": {
      "event_id": "event-001",
      "edge_id": "edge1",
      "flow_id": "flow-001",
      "session_id": "session-001"
    },
    "flow_summary": {
      "src_ip": "192.168.1.10",
      "dst_ip": "203.0.113.8",
      "src_port": 49231,
      "dst_port": 53,
      "protocol": "UDP",
      "packet_count": 18,
      "byte_count": 2048
    },
    "edge_assessment": {
      "edge_label": "Malware",
      "edge_confidence": 0.78,
      "svm_score": 0.91,
      "llm_label": "C2 Beaconing",
      "llm_confidence": null,
      "rule_hits": [],
      "feature_summary": {},
      "model_versions": {
        "edge_agent": "1.0.0",
        "llm_model": "Qwen3.5-0.8B"
      }
    },
    "lightweight_evidence": {
      "key_tokens": [],
      "protocol_anomalies": [],
      "behavior_summary": null,
      "sanitized_snippets": [],
      "statistical_features": {}
    },
    "local_context": {
      "similar_event_count": 1,
      "source_burst_score": null,
      "destination_burst_score": null,
      "is_first_seen": true,
      "impacted_host_count": 1,
      "recent_neighbor_events": []
    },
    "retrieval_handle": {
      "evidence_id": "evidence-001",
      "cache_ttl_seconds": 900,
      "available_levels": [
        "summary_plus",
        "evidence_plus",
        "correlated_flows",
        "raw_window"
      ],
      "max_raw_window_seconds": 10,
      "supports_correlated_flows": true,
      "supports_followup_tracking": true
    }
  }
}
```

成功响应：

```json
{
  "status": "stored",
  "event_id": "event-001",
  "case_id": "case-001",
  "edge_id": "edge1",
  "reported_at": "2026-04-12T10:12:30+00:00",
  "received_at": "2026-04-12T10:12:31+00:00"
}
```

### 4.2 历史归档契约（兼容保留）

#### POST `/api/v1/reports`

`EdgeReportIn` 仍存在，用于：

- 历史报告归档
- Edge 报告列表 / 最新报告展示
- 旧报告驱动的单 Edge / network 分析

### 4.3 允许字段

- `event.identity`
- `event.flow_summary`
- `event.edge_assessment`
- `event.lightweight_evidence`
- `event.local_context`
- `event.retrieval_handle`
- 兼容归档时的 `intel.summary/threats/statistics/metrics/tags/context`

### 4.4 禁止字段

任意层级均禁止出现以下字段或等价变体（与 `central-agent/app/security.py` 的校验保持一致）：

- `pcap`
- `payload`
- `payload_hex`
- `raw_packet`
- `raw_bytes`
- `flow_text`
- `packet_bytes`
- `packet_hex`
- `application_payload`
- `full_l7_content`

## 5. central-agent API

### 5.1 Edge / Archive

- `GET /api/v1/edges`
- `GET /api/v1/edges/{edge_id}/reports`
- `GET /api/v1/edges/{edge_id}/reports/latest`
- `POST /api/v1/edges/{edge_id}/analyze`
- `POST /api/v1/network/analyze`

### 5.2 Case Collaboration

- `POST /api/v1/events`
- `GET /api/v1/cases`
- `GET /api/v1/cases/{case_id}`
- `POST /api/v1/cases/{case_id}/review`
- `GET /api/v1/corrections`

`POST /api/v1/cases/{case_id}/review` keeps the same response contract regardless of the internal review runtime.

### 5.3 Training Readiness Rule

当前 correction record 已作为事实库落地，但训练执行仍 deferred：

- `correction record`：已进入线上事实存储
- `training deferred`：暂不做自动训练 / 微调 / 重训
- `export reserved`：样本导出与后续训练接口预留，但不在当前执行范围

## 6. 错误响应

`central-agent` 当前通过 HTTPException handler 输出：

```json
{
  "status": "error",
  "error_code": "EDGE_REPORT_NOT_FOUND",
  "message": "No reports found for edge_id `edge1`."
}
```

`edge-agent` retrieval / action 错误：

```json
{
  "error_code": "INVALID_CONTEXT_LEVEL",
  "message": "Unsupported level `invalid`."
}
```
