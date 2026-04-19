证据回拉与动作下发机制是探微架构中实现端云协同研判的核心通信契约。边缘节点在完成威胁检测后，将证据摘要与检索句柄上报至中心，中心在复核过程中按需回拉边缘侧缓存的详细证据，并在完成研判后下发跟踪或观察指令。这种设计确保了原始流量数据永不离开边缘节点，同时中心可获得足够的上下文进行跨节点关联分析与高质量裁决。

## 架构定位与设计约束

证据回拉与动作下发机制位于端云协作契约的中间层，向上连接中心研判闭环，向下衔接边缘检测流水线。整个通信流程遵循单向数据流原则：边缘向中心仅上报结构化情报与证据句柄，中心按需向边缘请求证据详情或下发动作指令，原始 pcap、payload 或原始字节永不进入中心侧。这种设计同时满足带宽约束与数据安全红线——边缘侧保留原始数据，中心侧仅获取可解释的结构化证据。

```mermaid
sequenceDiagram
    participant Edge as Edge Agent
    participant Cache as Evidence Cache
    participant Central as Central Agent
    participant Store as Report Store

    Edge->>Cache: 缓存证据 (evidence_id, level分层)
    Edge->>Central: POST /api/v1/events (Event Package)
    Central->>Store: 存储 Event + retrieval_handle
    
    Note over Central: Review Loop 触发
    Central->>Store: 读取案件与 Event
    Central->>Central: 判断是否需要更多上下文
    
    alt 需要更多上下文
        Central->>Edge: GET /api/v1/events/{event_id}/context
        Edge->>Cache: 查询证据 (level分层)
        Cache-->>Edge: 返回证据载荷
        Edge-->>Central: 返回上下文数据
        Central->>Central: 完成研判
    end
    
    alt 高置信度案件
        Central->>Edge: POST /api/v1/actions (track_entity)
        Edge-->>Central: 确认接收
    end
    
    Central->>Store: 记录时间线条目
```

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L812-L866), [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L1-L200)

## 证据缓存分层设计

边缘侧的证据缓存采用四级分层架构，每级包含不同粒度的证据信息，中心可根据研判需求请求特定级别的证据，从而在证据完整性与通信开销之间取得平衡。这种分层设计确保了中心在大多数情况下仅需回拉低级别证据，仅在必要时才请求完整的关联流或原始窗口数据。

| 证据级别 | 包含内容 | 典型使用场景 | 数据量级 |
|---------|---------|------------|---------|
| `summary_plus` | 摘要信息（threat headline、edge label、置信度） | 快速研判确认 | ~1KB |
| `evidence_plus` | summary + 核心证据（token 信息、分类详情） | 标签修正决策 | ~5-10KB |
| `correlated_flows` | evidence + 关联流信息 | 跨流关联分析 | ~20-50KB |
| `raw_window` | 全量信息（包含原始窗口数据） | 深度取证分析 | ~100KB+ |

EvidenceCache 类实现了一个线程安全的内存缓存，支持 TTL 过期淘汰与惰性清理。缓存键由 `event_id` 和 `evidence_id` 复合组成，确保同一事件可关联多个证据句柄。当中心请求证据时，缓存会验证 TTL 并在过期时抛出 KeyError，中心可据此判断证据是否已失效并决定是否需要重新请求边缘检测。

Sources: [edge-agent/app/evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81), [edge-agent/tests/test_evidence_cache.py](edge-agent/tests/test_evidence_cache.py#L1-L104)

## Retrieval Handle 契约

retrieval_handle 是边缘向中心上报的核心元数据之一，声明了该事件支持的证据回拉能力。这个结构随 Event Package 一并上传至中心，中心据此判断是否可以请求更多上下文以及支持哪些级别的证据检索。retrieval_handle 的设计遵循最小披露原则——仅声明能力而非暴露数据本身，中心在需要时才发起实际的数据请求。

```python
# retrieval_handle 结构定义 (位于 Event Package 内)
"retrieval_handle": {
    "evidence_id": "evidence-001",           # 证据唯一标识
    "cache_ttl_seconds": 900,                  # 缓存有效期
    "available_levels": [                      # 支持的证据级别
        "summary_plus",
        "evidence_plus", 
        "correlated_flows",
        "raw_window"
    ],
    "max_raw_window_seconds": 10,              # 原始窗口最大时长
    "supports_correlated_flows": true,         # 是否支持关联流查询
    "supports_followup_tracking": true         # 是否支持后续跟踪动作
}
```

Sources: [edge-agent/app/report_mapper.py](edge-agent/app/report_mapper.py#L200-L228), [central-agent/app/models.py](central-agent/app/models.py#L120-L200)

## 中心回拉证据流程

当 Review Loop 判定需要更多上下文时，会触发证据回拉流程。这个决策基于两个条件：边缘标签属于低信号类别（unknown、uncertain 等），或轻量级证据信号过于稀疏（有效信号数少于 2 个）。回拉流程首先选择可用的最低证据级别（通常是 `summary_plus`），然后通过 EdgeClient 向目标边缘节点发起 HTTP 请求。

中心侧的 EdgeClient 实现了完整的输入验证与安全约束：edge_id 必须匹配安全正则表达式 `^[A-Za-z0-9_-]{1,128}$`，event_id 与 evidence_id 不允许包含 URL 特殊字符，level 必须是支持的四个级别之一。更重要的是，EdgeClient 从环境变量 `EDGE_CONTEXT_URL_MAP` 读取边缘节点 URL 映射，确保中心只能访问预配置的边缘节点，防止 SSRF 攻击。

```python
# 中心请求边缘证据上下文
async def request_context(
    self,
    *,
    edge_id: str,
    event_id: str,
    evidence_id: str,
    level: str,
) -> dict[str, Any]:
    safe_edge_id = self._validate_edge_id(edge_id)
    safe_event_id = self._validate_token(event_id, field_name="event_id")
    safe_evidence_id = self._validate_token(evidence_id, field_name="evidence_id")
    safe_level = self._validate_token(level, field_name="level")
    base_url = self._require_base_url(safe_edge_id)
    # ... HTTP GET 请求 ...
```

边缘侧在收到请求后，从 EvidenceCache 中查询对应的证据载荷，并根据请求级别返回不同粒度的数据。如果缓存不存在或已过期，边缘返回 404 错误，中心可据此判断证据已失效。所有证据请求与响应都会被记录到案件时间线中，形成完整的审计轨迹。

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L1-L200), [edge-agent/app/main.py](edge-agent/app/main.py#L812-L840)

## 动作下发机制

动作下发是中心向边缘传递指令的通道，当前支持两种动作类型：`increase_observation` 用于请求边缘延长观察周期，`track_entity` 用于请求边缘持续跟踪特定实体。动作下发遵循事件驱动原则——仅由 Review Loop 在特定条件下触发，而非主动轮询或定时任务。

`increase_observation` 动作在两种场景下触发：一是中心请求更多上下文后自动下发，二是在研判过程中 LLM 建议需要更多信息。这个动作会返回边缘侧的观察 TTL，中心据此了解边缘将持续监控多长时间。`track_entity` 动作仅在案件裁决为高置信度（≥0.9）且 retrieval_handle 声明支持后续跟踪时才触发，用于边缘对已确认威胁实体的持续监控。

```python
# 边缘侧动作处理
@app.post("/api/v1/actions")
async def execute_action(request: dict[str, Any]) -> dict[str, Any]:
    action_type = str(request.get("action_type") or "").strip()
    
    if action_type == "increase_observation":
        return {
            "status": "accepted",
            "action_type": action_type,
            "case_id": request.get("case_id"),
            "event_id": request.get("event_id"),
            "tracking_ttl_seconds": evidence_cache.default_ttl_seconds,
        }
    
    if action_type == "track_entity":
        return {
            "status": "accepted",
            "action_type": action_type,
            "case_id": request.get("case_id"),
            "event_id": request.get("event_id"),
            "tracked_entity": request.get("entity"),
        }
    
    raise HTTPException(status_code=400, ...)
```

Sources: [edge-agent/app/main.py](edge-agent/app/main.py#L841-L866), [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L244-L280)

## Review Loop 与端云协作

Review Loop 是证据回拉与动作下发的核心编排者。它在每次案件复核时，首先评估是否需要请求更多上下文，如果需要则调用 EdgeClient 发起证据回拉，随后自动下发 `increase_observation` 动作。在完成研判后，如果案件被确认为高置信度威胁，Review Loop 还会评估是否需要下发 `track_entity` 动作，实现从检测到跟踪的闭环。

这个流程的关键设计是防止重复回拉：Review Loop 会检查案件时间线中是否存在待处理的上下文请求，如果有且未被新事件打断，则跳过本次回拉。这个机制确保了中心不会在等待边缘响应期间反复发送相同的请求，避免了资源浪费与边缘侧的负载压力。

Sources: [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L60-L150), [central-agent/tests/test_review_loop.py](central-agent/tests/test_review_loop.py#L1-L200)

## 安全边界与数据红线

证据回拉与动作下发机制严格遵循端云数据安全红线。Event Package 结构定义了允许字段与禁止字段清单：允许上报的字段包括 `identity`、`flow_summary`、`edge_assessment`、`lightweight_evidence`、`local_context` 和 `retrieval_handle`；严格禁止的字段包括 `pcap`、`payload`、`raw_packet`、`raw_bytes`、`packet_hex` 等原始数据变体。central-agent 的 security 模块会在入库前校验这些约束，违规数据将被拒绝。

EdgeClient 的 URL 映射机制也是关键的安全控制点。中心只能访问 `EDGE_CONTEXT_URL_MAP` 环境变量中预配置的边缘节点，这个映射在启动时加载并验证每个 URL 的协议、主机名与路径安全性。未配置的边缘 ID 将被拒绝，防止中心被诱导访问任意内网地址。

Sources: [central-agent/app/security.py](central-agent/app/security.py), [docs/references/api_specs.md](docs/references/api_specs.md#L500-L556)

## 时序与状态管理

证据回拉的成功依赖于边缘侧缓存的生命周期管理。EvidenceCache 默认 TTL 为 900 秒（15 分钟），这个时长足够中心完成大多数案件的复核流程。如果边缘节点重启或缓存被清理，中心将收到 404 响应，此时 Review Loop 应记录时间线条目并继续执行基于现有证据的研判。

案件时间线是端云协作状态的完整记录。每条时间线条目包含 `entry_type` 和 `payload` 字段，用于记录上下文请求、动作下发、案件裁决等关键事件。这个时间线不仅用于审计追踪，还用于判断是否有待处理的上下文请求，防止重复回拉。

Sources: [edge-agent/app/evidence_cache.py](edge-agent/app/evidence_cache.py#L17-L40), [central-agent/app/review_loop.py](central-agent/app/review_loop.py#L283-L315)

## 延伸阅读

- [案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)：证据回拉的触发时机与复核决策流程
- [Event Package 结构定义](25-event-package-jie-gou-ding-yi)：retrieval_handle 的完整契约定义
- [端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian)：数据上传的禁止字段与校验规则
- [端云协作契约测试](38-duan-yun-xie-zuo-qi-yue-ce-shi)：回拉与下发机制的集成测试验证