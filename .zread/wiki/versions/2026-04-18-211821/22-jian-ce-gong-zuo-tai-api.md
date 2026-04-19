检测工作台 API 是探微系统的**统一控制面入口**，提供流量检测任务编排、多边缘节点协同、威胁报告查询以及中心研判等核心能力。作为前端与后端服务之间的网关，它将复杂的端云协作流程封装为简洁的 RESTful 接口，使得开发者能够通过单一入口完成从流量上传到威胁研判的全链路操作。该 API 层严格遵循**白名单通信边界**，所有外部请求均通过 console 路由分发至 edge-agent 或 central-agent，确保架构的清晰性与安全性。

Sources: [main.py](console/backend/app/main.py#L1-L50), [api_specs.md](docs/references/api_specs.md#L1-L65)

## 架构定位与通信拓扑

检测工作台 API 在三层架构中扮演**控制面网关**角色，其核心职责包括：**请求路由**（将前端请求分发至 edge-agent 或 central-agent）、**状态聚合**（收集多边缘节点的检测结果并统一呈现）、**降级隔离**（当中心控制面不可用时，保证边缘检测闭环仍可完成）、**数据适配**（将 central-agent 的内部数据结构转换为前端可消费的视图模型）。这种设计确保了前端开发者无需关注底层服务拓扑，只需与统一 API 交互即可获得完整的威胁检测能力。

```mermaid
graph TB
    Client[前端客户端<br/>React SPA]
    
    subgraph Console["Console 控制面网关 :3000"]
        DetectAPI[检测工作台 API]
        EdgeRouting[边缘路由<br/>edge_routing.py]
        CentralClient[中心客户端<br/>central_client.py]
    end
    
    subgraph EdgeLayer["边缘检测层"]
        Edge1[Edge-Agent :8002]
        Edge2[Edge-Agent-2 :8002]
        SVM[SVM-Filter :8001]
        LLM[LLM-Model :8090]
    end
    
    subgraph CenterLayer["中心研判层"]
        Central[Central-Agent :8003]
    end
    
    Client -->|上传流量/查询状态| DetectAPI
    DetectAPI -->|任务分发| EdgeRouting
    EdgeRouting -->|定向/广播| Edge1
    EdgeRouting -->|定向/广播| Edge2
    Edge1 -->|初筛| SVM
    Edge1 -->|精判| LLM
    DetectAPI -->|案件查询| CentralClient
    CentralClient -->|复核/研判| Central
    
    Edge1 -.->|上报事件| Central
    Central -.->|回拉证据| Edge1
    
    style DetectAPI fill:#4A90E2,stroke:#2E5C8A,color:#fff
    style EdgeRouting fill:#7B68EE,stroke:#5A4FCF,color:#fff
    style CentralClient fill:#7B68EE,stroke:#5A4FCF,color:#fff
```

Sources: [main.py](console/backend/app/main.py#L564-L745), [api_specs.md](docs/references/api_specs.md#L66-L100)

## 流量检测 API

流量检测是检测工作台的核心能力，支持 pcap/pcapng 文件上传与演示样本快速触发两种模式。系统采用**异步任务模式**处理检测请求，立即返回 task_id，客户端通过轮询状态接口获取进度，最终通过结果接口获取完整威胁报告。这种设计避免了长时间 HTTP 连接占用，同时为多边缘广播检测提供了灵活的状态管理机制。

### POST /api/detect - 上传流量检测

**功能描述**：接收客户端上传的 pcap/pcapng 文件，启动异步检测任务。系统验证文件格式后，生成唯一 task_id，将文件暂存至 UPLOAD_DIR，并在后台异步执行流重组 → SVM 初筛 → LLM 精判 → 事件聚合四阶段流水线。

**请求示例**：
```bash
curl -X POST http://localhost:3000/api/detect \
  -F "file=@malware_traffic.pcapng"
```

**响应结构**：
```json
{
  "status": "success",
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "Detection task started"
}
```

**处理流程**：
1. **格式验证**：仅接受 .pcap 和 .pcapng 扩展名文件，其他格式返回 400 错误
2. **任务初始化**：生成 UUID 作为 task_id，初始化状态为 `pending`，进度为 0%
3. **文件持久化**：将上传文件保存为 `{task_id}_{filename}` 至 UPLOAD_DIR（默认 `/app/uploads`）
4. **后台执行**：启动异步任务调用 edge-agent 的 `/api/detect` 接口
5. **边缘路由**：默认路由至 edge1（可通过环境变量 `EDGE_AGENT_URL` 配置）

Sources: [main.py](console/backend/app/main.py#L615-L656), [edge_routing.py](console/backend/app/edge_routing.py#L1-L43)

### POST /api/detect-demo - 演示样本快速检测

**功能描述**：使用内置演示样本触发检测，支持**单边缘定向**与**多边缘广播**两种模式。演示样本位于 `data/test_traffic/demo_show/` 目录，包含永恒之蓝漏洞利用、DNS 隧道等典型威胁场景。

**请求参数**：
| 参数名 | 类型 | 必填 | 默认值 | 说明 |
|--------|------|------|--------|------|
| sample_id | string | 是 | - | 演示样本文件名，如 `永恒之蓝.pcapng` |
| edge_id | string | 否 | edge1 | 主目标边缘节点 ID |
| broadcast_enabled | boolean | 否 | false | 是否启用广播模式 |
| broadcast_edge_ids | array[string] | 否 | [] | 广播目标边缘节点列表 |

**单边缘定向示例**：
```bash
curl -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{
    "sample_id": "永恒之蓝.pcapng",
    "edge_id": "edge2",
    "broadcast_enabled": false
  }'
```

**多边缘广播示例**：
```bash
curl -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{
    "sample_id": "永恒之蓝.pcapng",
    "edge_id": "edge1",
    "broadcast_enabled": true,
    "broadcast_edge_ids": ["edge1", "edge2", "edge3"]
  }'
```

**响应结构**（与 `/api/detect` 一致）：
```json
{
  "status": "success",
  "task_id": "550e8400-e29b-41d4-a716-446655440001",
  "message": "Detection task started"
}
```

**广播模式行为**：
- **并行分发**：样本文件同时发送至 `broadcast_edge_ids` 中所有边缘节点
- **状态聚合**：主任务状态反映所有子任务的整体进度
- **结果优先级**：最终结果取 `edge_id` 指定的主节点结果，若失败则取首个成功节点结果
- **失败隔离**：部分边缘节点失败不影响整体任务完成，失败信息记录在 `edge_failures` 字段

Sources: [main.py](console/backend/app/main.py#L672-L728), [edge_routing.py](console/backend/app/edge_routing.py#L12-L43)

### GET /api/demo-samples - 查询演示样本列表

**功能描述**：返回系统内置的所有演示样本，供前端展示样本选择器。样本信息包含文件名、显示名称、文件大小等元数据。

**响应结构**：
```json
[
  {
    "id": "永恒之蓝.pcapng",
    "filename": "永恒之蓝.pcapng",
    "display_name": "永恒之蓝",
    "size_bytes": 24578
  },
  {
    "id": "dns-tunnel.pcapng",
    "filename": "dns-tunnel.pcapng",
    "display_name": "Dns Tunnel",
    "size_bytes": 18342
  }
]
```

**样本定位逻辑**：
- **环境变量优先**：若配置 `DEMO_SAMPLES_DIR`，则使用配置路径
- **容器环境**：默认路径 `/app/demo-samples`
- **开发环境**：自动回溯查找 `data/test_traffic/demo_show` 目录

Sources: [main.py](console/backend/app/main.py#L657-L671), [演示与测试数据说明.md](docs/比赛文档/演示与测试数据说明.md#L65-L99)

### GET /api/status/{task_id} - 轮询检测进度

**功能描述**：查询异步任务的当前状态与进度百分比。前端通过每秒轮询此接口获取实时反馈，展示五阶段流水线的执行位置。

**请求示例**：
```bash
curl http://localhost:3000/api/status/550e8400-e29b-41d4-a716-446655440000
```

**响应结构**：
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "processing",
  "stage": "svm_filtering",
  "progress": 50,
  "message": "SVM 初筛丢弃正常流量"
}
```

**阶段映射表**：
| 后端阶段 | 前端显示进度 | 前端显示消息 | 说明 |
|----------|-------------|-------------|------|
| pending | 0% | 等待处理 | 任务已创建，等待调度 |
| flow_reconstruction | 25% | 正在提取五元组、重组流 | 解析 pcap，提取流特征 |
| svm_filtering | 50% | SVM 初筛丢弃正常流量 | 支持向量机快速过滤 |
| llm_inference | 75% | 大模型正在进行 Token 推理 | LLM 精判威胁类型 |
| completed | 100% | 检测完成 | 任务成功结束 |
| failed | 0% | 检测失败 | 任务异常终止 |

**错误响应**：
```json
{
  "detail": "Task not found"
}
```

Sources: [main.py](console/backend/app/main.py#L730-L744), [main.py](console/backend/app/main.py#L232-L289)

### GET /api/result/{task_id} - 获取检测结果

**功能描述**：当任务状态为 `completed` 时，返回完整的威胁检测报告。报告包含统计摘要、威胁列表、事件聚合结果以及中心上报元数据。

**请求示例**：
```bash
curl http://localhost:3000/api/result/550e8400-e29b-41d4-a716-446655440000
```

**响应结构**：
```json
{
  "meta": {
    "task_id": "550e8400-e29b-41d4-a716-446655440000",
    "timestamp": "2025-04-12T10:00:00Z",
    "agent_version": "edge-agent-v1",
    "processing_time_ms": 1250,
    "central_reporting": {
      "status": "stored",
      "event_id": "event-001",
      "case_id": "case-001",
      "evidence_id": "evidence-001"
    }
  },
  "statistics": {
    "total_packets": 1500,
    "total_flows": 150,
    "normal_flows_dropped": 148,
    "anomaly_flows_detected": 2,
    "svm_filter_rate": "98.67%",
    "bandwidth_reduction": "78.5%"
  },
  "threats": [
    {
      "id": "threat-001",
      "five_tuple": {
        "src_ip": "192.168.1.100",
        "src_port": 54321,
        "dst_ip": "10.0.0.1",
        "dst_port": 443,
        "protocol": "TCP"
      },
      "classification": {
        "primary_label": "Malware",
        "secondary_label": "Botnet",
        "confidence": 0.92,
        "model": "Qwen3.5-0.8B"
      },
      "flow_metadata": {
        "start_time": "2025-04-12T09:55:00Z",
        "end_time": "2025-04-12T10:00:00Z",
        "packet_count": 10,
        "byte_count": 5120,
        "avg_packet_size": 512.0
      },
      "token_info": {
        "token_count": 156,
        "truncated": false
      }
    }
  ],
  "incidents": [
    {
      "incident_id": "incident-001",
      "headline": "SMB 漏洞利用行为检测",
      "final_label": "Exploit",
      "risk_level": "high",
      "supporting_threat_count": 2,
      "supporting_threat_ids": ["threat-001", "threat-002"],
      "top_evidence_signals": [
        "目标端口 445 异常访问",
        "SMB 协议漏洞特征匹配"
      ],
      "rationale": "检测到针对 SMB 服务的漏洞利用流量，建议立即隔离受影响主机"
    }
  ],
  "metrics": {
    "original_pcap_size_bytes": 24578,
    "json_output_size_bytes": 5287,
    "bandwidth_saved_percent": 78.5
  }
}
```

**关键字段说明**：
- **meta.central_reporting**：事件上报至 central-agent 后的元数据，包含事件 ID、案件 ID、证据 ID 等关联信息
- **statistics.svm_filter_rate**：SVM 初筛阶段过滤掉的正常流量比例，典型值为 95%-99%
- **incidents**：事件聚合引擎输出的威胁叙事，提供高于单流粒度的威胁结论
- **metrics.bandwidth_saved_percent**：通过 token 化压缩节省的带宽百分比

**错误响应**：
```json
{
  "status": "error",
  "error_code": "DETECTION_FAILED",
  "message": "Edge-agent timeout after 600 seconds"
}
```

Sources: [main.py](console/backend/app/main.py#L745-L773), [api_specs.md](docs/references/api_specs.md#L45-L120)

## 边缘节点管理 API

边缘节点管理 API 提供多边缘节点的状态查询、报告访问以及中心分析触发能力。这些接口通过 `central_client.py` 代理 central-agent 的控制面接口，并在 central-agent 不可用时提供**降级 Mock 数据**，确保前端功能完整性。

### GET /api/edges - 查询边缘节点列表

**功能描述**：返回所有已注册边缘节点的运行状态与最新威胁摘要，用于前端展示边缘节点总览页面。

**响应结构**：
```json
[
  {
    "edge_id": "edge1",
    "display_name": "Edge1",
    "status": "online",
    "location": "Central Archive",
    "last_reported_at": "2025-04-12T10:00:00Z",
    "threat_count": 5,
    "risk_level": "high"
  },
  {
    "edge_id": "edge2",
    "display_name": "Edge2",
    "status": "online",
    "location": "Central Archive",
    "last_reported_at": "2025-04-12T09:45:00Z",
    "threat_count": 0,
    "risk_level": "low"
  }
]
```

**降级策略**：
- 当 central-agent 不可用时，返回预定义的 Mock 节点数据
- 风险等级根据威胁数量动态计算：≥3 为 high，≥1 为 medium，0 为 low

Sources: [main.py](console/backend/app/main.py#L569-L573), [central_client.py](console/backend/app/central_client.py#L27-L86)

### GET /api/edges/{edge_id}/reports/latest - 获取最新报告

**功能描述**：返回指定边缘节点的最新检测报告，前端首页以此展示该节点的当前威胁态势。

**响应结构**：
```json
{
  "edge_id": "edge1",
  "report_id": "report-20250412-001",
  "generated_at": "2025-04-12T10:00:00Z",
  "summary": {
    "threat_count": 5,
    "risk_level": "high",
    "top_threat_type": "Botnet",
    "top_target_port": 445
  },
  "threats": [...],
  "incidents": [...]
}
```

Sources: [main.py](console/backend/app/main.py#L574-L578), [central_client.py](console/backend/app/central_client.py#L88-L101)

### POST /api/edges/{edge_id}/analyze - 触发单边缘分析

**功能描述**：手动触发 central-agent 对指定边缘节点的深度分析，触发 LLM 辅助威胁研判与行动建议生成。

**请求示例**：
```bash
curl -X POST http://localhost:3000/api/edges/edge1/analyze
```

**响应结构**：
```json
{
  "edge_id": "edge1",
  "report_id": "report-20250412-001",
  "generated_at": "2025-04-12T10:00:00Z",
  "summary": {...},
  "threats": [...],
  "incidents": [...],
  "analysis": {
    "summary": "检测到 SMB 漏洞利用行为，建议立即修补相关漏洞并隔离受影响主机",
    "recommended_actions": [
      "隔离主机 192.168.1.100",
      "更新 SMB 服务补丁",
      "检查横向移动迹象"
    ]
  }
}
```

Sources: [main.py](console/backend/app/main.py#L584-L588), [central_client.py](console/backend/app/central_client.py#L103-L123)

### POST /api/network/analyze - 触发全网研判

**功能描述**：触发跨边缘节点的协同分析，识别跨节点的关联威胁信号（如共享 IOC、共享身份标识等）。

**请求参数**：
```json
{
  "edge_ids": ["edge1", "edge2", "edge3"]
}
```

**响应结构**：
```json
{
  "analysis_id": "network-analysis-20250412-001",
  "generated_at": "2025-04-12T10:00:00Z",
  "summary": {
    "edge_count": 3,
    "edges_with_alerts": 2,
    "total_threats": 8,
    "highest_risk_edge": "edge1",
    "recommended_action": "隔离主机 workstation-7，其同时出现在 edge1 与 edge2 的威胁事件中"
  },
  "edges": [
    {
      "edge_id": "edge1",
      "display_name": "Edge1",
      "threat_count": 5,
      "risk_level": "high",
      "generated_at": "2025-04-12T10:00:00Z"
    },
    {
      "edge_id": "edge2",
      "display_name": "Edge2",
      "threat_count": 3,
      "risk_level": "medium",
      "generated_at": "2025-04-12T09:45:00Z"
    }
  ]
}
```

Sources: [main.py](console/backend/app/main.py#L589-L594), [central_client.py](console/backend/app/central_client.py#L125-L202)

## 案件与复核 API

案件与复核 API 提供威胁案件的查询、详情访问以及复核触发能力。这些接口同样通过 `central_client.py` 代理 central-agent，支持查看跨边缘关联的威胁叙事。

### GET /api/cases - 查询案件列表

**功能描述**：返回 central-agent 创建的所有威胁案件，每个案件代表一组跨边缘或单边缘的关联威胁事件。

**响应结构**：
```json
[
  {
    "case_id": "case-001",
    "primary_event_id": "event-001",
    "status": "new",
    "priority": "medium",
    "edge_ids": ["edge1", "edge2"],
    "opened_at": "2025-04-12T10:00:00Z",
    "updated_at": "2025-04-12T10:01:30Z",
    "final_label": null,
    "final_confidence": null,
    "resolution_reason": null
  }
]
```

**案件状态说明**：
| 状态 | 说明 |
|------|------|
| new | 新创建案件，待复核 |
| under_review | 正在进行复核循环 |
| confirmed | 已确认威胁，建议处置 |
| corrected | 已纠正边缘结论 |
| false_positive | 已确认为误报 |

Sources: [main.py](console/backend/app/main.py#L595-L599), [api_specs.md](docs/references/api_specs.md#L185-L260)

### GET /api/cases/{case_id} - 查询案件详情

**功能描述**：返回指定案件的完整详情，包含关联事件列表、跨边缘信号汇总、时间线以及当前复核状态。

**响应结构**：
```json
{
  "case_id": "case-001",
  "primary_event_id": "event-001",
  "status": "under_review",
  "priority": "high",
  "edge_ids": ["edge1", "edge2"],
  "opened_at": "2025-04-12T10:00:00Z",
  "updated_at": "2025-04-12T10:05:00Z",
  "final_label": null,
  "final_confidence": null,
  "resolution_reason": null,
  "correlation_summary": {
    "case_id": "case-001",
    "event_count": 2,
    "edge_count": 2,
    "edge_ids": ["edge1", "edge2"],
    "label_counts": {
      "Botnet": 2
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
      "first_reported_at": "2025-04-12T10:00:00Z",
      "last_reported_at": "2025-04-12T10:04:00Z",
      "window_seconds": 240
    }
  },
  "events": [...],
  "timeline": [...],
  "review": {
    "decision": "request_more_context",
    "reason": "edge_signal_low",
    "level": "summary_plus"
  }
}
```

**跨边缘信号类型**：
| signal_type | 说明 | 示例 |
|-------------|------|------|
| shared_identity | 共享身份标识 | 同一主机 ID 出现在多个边缘 |
| shared_ioc | 共享 IOC 指标 | 同一恶意域名在多处出现 |
| temporal_correlation | 时序相关性 | 多边缘事件时间窗口重叠 |

Sources: [api_specs.md](docs/references/api_specs.md#L260-L360)

### POST /api/cases/{case_id}/review - 触发案件复核

**功能描述**：手动触发 central-agent 的复核循环，请求 LLM 辅助判断或请求更多证据上下文。

**请求示例**：
```bash
curl -X POST http://localhost:3000/api/cases/case-001/review
```

**响应结构**：
```json
{
  "case_id": "case-001",
  "decision": "confirm",
  "final_label": "C2",
  "final_confidence": 0.93,
  "reason": "Cross-edge signals indicate coordinated beaconing.",
  "context": {
    "event_id": "event-001",
    "evidence_id": "evidence-001",
    "level": "summary_plus",
    "payload": {...}
  }
}
```

**复核决策类型**：
| decision | 说明 |
|----------|------|
| confirm | 确认威胁，建议处置 |
| correct | 纠正边缘标签（如将 Botnet 改为 C2） |
| request_more_context | 请求更多证据（触发证据回拉） |

Sources: [main.py](console/backend/app/main.py#L605-L609), [api_specs.md](docs/references/api_specs.md#L360-L410)

### GET /api/corrections - 查询纠正记录

**功能描述**：返回所有边缘结论被 central-agent 纠正的记录，用于评估边缘检测准确率与模型改进依据。

**响应结构**：
```json
[
  {
    "record_id": "corr-001",
    "case_id": "case-001",
    "event_id": "event-001",
    "edge_id": "edge1",
    "flow_id": "flow-001",
    "edge_label": "Botnet",
    "edge_confidence": 0.76,
    "central_label": "C2",
    "central_confidence": 0.93,
    "correction_reason": "Cross-edge signals indicate coordinated beaconing.",
    "initial_evidence_summary": {...},
    "retrieved_context_summary": {...},
    "model_versions": {...},
    "review_status": "confirmed",
    "created_at": "2025-04-12T10:05:00Z"
  }
]
```

Sources: [main.py](console/backend/app/main.py#L610-L614), [api_specs.md](docs/references/api_specs.md#L410-L445)

## 核心设计模式

### 异步任务模式

检测任务采用**异步任务 + 状态轮询**模式，避免长时间 HTTP 连接占用。任务状态存储在内存字典中（生产环境应替换为 Redis），包含五个阶段的状态机流转。前端通过每秒轮询 `/api/status/{task_id}` 获取实时进度，当状态为 `completed` 时调用 `/api/result/{task_id}` 获取最终结果。

```mermaid
stateDiagram-v2
    [*] --> pending: 创建任务
    pending --> flow_reconstruction: 开始检测
    flow_reconstruction --> svm_filtering: 流重组完成
    svm_filtering --> llm_inference: SVM 初筛完成
    llm_inference --> completed: LLM 精判完成
    llm_inference --> failed: 推理异常
    svm_filtering --> failed: 服务不可用
    flow_reconstruction --> failed: 文件解析失败
    
    completed --> [*]: 返回结果
    failed --> [*]: 返回错误
```

Sources: [main.py](console/backend/app/main.py#L78-L155), [main.py](console/backend/app/main.py#L203-L231)

### 降级隔离策略

当 central-agent 不可用时，console 后端通过 `central_client.py` 提供**降级 Mock 数据**，确保前端功能可用。降级策略遵循以下原则：
- **边缘检测闭环不受影响**：edge-agent 的检测结果正常返回，只是无法上报至 central-agent
- **控制面查询返回 Mock 数据**：案件列表、纠正记录等返回空数组或预设 Mock 对象
- **日志记录降级事件**：所有降级行为通过 logger 记录，便于运维排查

Sources: [central_client.py](console/backend/app/central_client.py#L88-L115), [api_specs.md](docs/references/api_specs.md#L56-L64)

### 多边缘广播机制

广播检测通过 `edge_routing.py` 的 `resolve_edge_targets` 函数实现目标边缘解析：
1. **单边缘模式**：`broadcast_enabled=false` 时，仅路由至 `edge_id` 指定的单一边缘
2. **广播模式**：`broadcast_enabled=true` 时，路由至 `broadcast_edge_ids` 列表中所有边缘
3. **环境变量配置**：通过 `EDGE_URL_MAP` 环境变量配置 edge_id 到 URL 的映射

Sources: [edge_routing.py](console/backend/app/edge_routing.py#L12-L43), [main.py](console/backend/app/main.py#L392-L448)

## 错误处理与状态码

| HTTP 状态码 | 说明 | 典型场景 |
|------------|------|---------|
| 200 OK | 请求成功 | 所有正常响应 |
| 400 Bad Request | 请求参数错误 | 无效文件格式、缺少必填参数 |
| 404 Not Found | 资源不存在 | task_id 不存在、edge_id 不存在 |
| 500 Internal Server Error | 内部错误 | edge-agent 不可用、检测超时 |

**错误响应格式**：
```json
{
  "detail": "Invalid file format. Only .pcap and .pcapng files are accepted"
}
```

Sources: [main.py](console/backend/app/main.py#L618-L627), [main.py](console/backend/app/main.py#L731-L744)

## 后续阅读

检测工作台 API 是理解整个探微系统的起点。建议按以下顺序深入阅读：

1. **[案件查询与复核接口](23-an-jian-cha-xun-yu-fu-he-jie-kou)**：深入了解 central-agent 的案件管理机制与复核循环流程
2. **[单 Edge 分析与全网研判](24-dan-edge-fen-xi-yu-quan-wang-yan-pan)**：理解跨边缘关联分析的实现原理与信号提取算法
3. **[Event Package 结构定义](25-event-package-jie-gou-ding-yi)**：掌握边缘到中心的事件上报契约与证据分级机制
4. **[五阶段检测工作流](7-wu-jie-duan-jian-ce-gong-zuo-liu)**：了解检测任务的完整生命周期与阶段转换条件