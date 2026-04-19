Retrieval Handle 是端云协作架构中的核心机制，它为中心智能体提供了按需拉取边缘证据的能力，同时通过四级证据级别实现了数据精度与网络开销的平衡。该机制遵循"边缘智能体上报轻量摘要，中心智能体按需拉取详细证据"的协作原则，在保证分析质量的前提下最大程度降低了跨网络传输负担。

## 架构定位与核心价值

在[三层架构拓扑](6-san-ceng-jia-gou-tuo-bu-yu-zhi-ze-bian-jie)中，边缘智能体负责实时流量检测并产生初步威胁判断，中心智能体则承担跨节点关联分析与复核裁决职责。两端之间的数据传输契约需要平衡三个矛盾需求：**网络带宽约束**要求最小化跨网络数据量，**分析深度需求**要求提供充分证据支撑，**实时性目标**要求避免同步等待原始数据。

Retrieval Handle 通过"句柄 + 缓存"模式解决了这一三角矛盾：边缘智能体在本地缓存完整证据数据，仅向中心上报轻量级 Event Package，并在 Package 中嵌入 Retrieval Handle 作为证据拉取凭证；中心智能体在复核案件时，可根据 lightweight_evidence 的信号强度判断是否需要拉取更多证据，若需要则通过 Handle 按指定级别从边缘拉取。这种"延迟加载"机制确保了默认路径的轻量化，同时保留了深度分析的完整能力。

```mermaid
sequenceDiagram
    participant Edge as 边缘智能体
    participant Cache as 本地证据缓存
    participant Central as 中心智能体
    
    Edge->>Cache: 存储完整证据数据<br/>(summary + evidence + flows + raw)
    Edge->>Central: 上报 Event Package<br/>含 lightweight_evidence + retrieval_handle
    Central->>Central: 复核案件<br/>评估证据充分性
    
    alt 证据充分
        Central->>Central: 直接完成裁决
    else 证据不足
        Central->>Edge: GET /api/v1/events/{event_id}/context<br/>?evidence_id=xxx&level=evidence_plus
        Edge->>Cache: 按 (event_id, evidence_id) 索引<br/>按 level 过滤字段
        Cache-->>Edge: 返回级别匹配的证据
        Edge-->>Central: 返回详细证据
        Central->>Central: 基于增强证据完成裁决
    end
```

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81), [report_mapper.py](edge-agent/app/report_mapper.py#L218-L225)

## Retrieval Handle 结构定义

Retrieval Handle 是嵌入在 Event Package 中的元数据对象，包含证据拉取所需的所有定位信息和能力声明。其完整结构定义如下：

```json
{
  "evidence_id": "evidence-task-001",
  "cache_ttl_seconds": 900,
  "available_levels": ["summary_plus", "evidence_plus", "correlated_flows", "raw_window"],
  "max_raw_window_seconds": 10,
  "supports_correlated_flows": true,
  "supports_followup_tracking": true
}
```

| 字段 | 类型 | 含义 | 约束 |
|------|------|------|------|
| `evidence_id` | string | 证据缓存条目的唯一标识，与 `event_id` 组合构成复合主键 | 非空字符串，建议格式 `evidence-{task_id}` |
| `cache_ttl_seconds` | integer | 证据缓存的存活时间，过期后缓存自动清理 | 默认 900 秒（15 分钟），最小值 1 秒 |
| `available_levels` | array | 该事件支持的证据级别列表，按精度从低到高排序 | 必须包含 `summary_plus`，通常包含全部四级 |
| `max_raw_window_seconds` | integer | `raw_window` 级别下最大时间窗口范围，防止传输过大数据包 | 默认 10 秒 |
| `supports_correlated_flows` | boolean | 是否支持关联流证据拉取，取决于边缘节点是否启用了流关联功能 | 布尔值 |
| `supports_followup_tracking` | boolean | 是否支持实体跟踪动作下发，用于高置信度案件的持续监控 | 布尔值 |

Handle 的生成逻辑位于边缘智能体的检测流程末端，在构建 Event Package 时通过 `build_event_package` 函数填充 retrieval_handle 字段，同时将完整证据数据存入 EvidenceCache。这一双重操作确保了 Handle 与缓存数据的一致性。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L158-L225), [main.py](edge-agent/app/main.py#L320-L337), [api_specs.md](docs/references/api_specs.md#L445-L457)

## 四级证据级别体系

证据级别是该机制的核心创新点，它将证据数据按"精度-开销"权衡划分为四个层次，中心智能体可根据分析需求选择合适级别。级别定义遵循严格的包含关系：高级别自动包含所有低级别数据，形成单向增强的数据视图。

### 级别层次关系

```
summary_plus (基础层)
    ├── summary 字段
    │
evidence_plus (增强层)
    ├── summary (继承)
    └── evidence (新增)
        │
correlated_flows (关联层)
    ├── summary (继承)
    ├── evidence (继承)
    └── correlated_flows (新增)
        │
raw_window (原始层)
    ├── summary (继承)
    ├── evidence (继承)
    ├── correlated_flows (继承)
    └── raw_window (新增)
```

### 各级别详细定义

| 级别 | 包含内容 | 典型用途 | 数据量估算 |
|------|----------|----------|-----------|
| **summary_plus** | `summary` 对象：事件标题、风险等级、威胁数量等顶层信息 | 快速研判、案件列表展示、跨节点关联信号提取 | ~500 bytes |
| **evidence_plus** | 在 summary_plus 基础上增加 `evidence` 对象：五元组、流量元数据、Token 信息、边缘分类结果 | 中心复核时的标准级别，提供足够细节支撑二次分类判断 | ~2-5 KB |
| **correlated_flows** | 在 evidence_plus 基础上增加 `correlated_flows` 数组：与威胁事件存在时序/空间关联的其他流记录 | 跨流模式分析、攻击链重构、横向移动检测 | ~10-50 KB |
| **raw_window** | 在 correlated_flows 基础上增加 `raw_window` 对象：指定时间窗口内的原始流量片段（已脱敏） | 深度取证分析、协议逆向、特征工程样本采集 | 受 max_raw_window_seconds 约束，通常 < 100 KB |

EvidenceCache 的 `get` 方法通过条件判断实现级别过滤逻辑：根据请求的 level 参数，按预定义的包含关系构造返回 payload。这种设计避免了为每个级别单独存储副本，实现了存储效率与检索灵活性的平衡。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L7-L10), [evidence_cache.py](edge-agent/app/evidence_cache.py#L54-L77)

## 边缘端证据缓存机制

EvidenceCache 是边缘智能体本地管理证据数据的核心组件，它提供线程安全的缓存存储、TTL 过期清理和级别过滤检索三大能力。缓存以 `(event_id, evidence_id)` 复合键索引，确保同一事件可能存在的多个证据版本不会冲突。

### 缓存写入流程

在检测流程完成并生成 Event Package 前，边缘智能体调用 `_cache_event_evidence` 将完整证据数据写入缓存，写入时需提供四个证据层级所需的所有数据：

```python
evidence_cache.put(
    event_id="event-001",
    evidence_id="evidence-001",
    summary={"headline": "DNS Tunneling Detected", "risk_level": "high", "threat_count": 1},
    evidence={"five_tuple": {...}, "flow_metadata": {...}, "traffic_tokens": [...], "edge_classification": {...}},
    correlated_flows=[{"flow_id": "flow-002", "relation": "temporal_proximity"}],
    raw_window={"window_seconds": 5, "packet_count": 42, "sanitized_payload": "..."},
    ttl_seconds=900
)
```

写入操作会触发一次过期条目清理（evict_expired_locked），确保缓存不会无限增长。每个缓存条目存储 `expires_at` 时间戳而非剩余秒数，避免定时器漂移问题。

### 级别检索逻辑

当中心智能体请求证据时，边缘智能体通过 `GET /api/v1/events/{event_id}/context` API 接收请求，参数包括 `evidence_id` 和 `level`。EvidenceCache.get 方法根据 level 返回对应精度的数据：

- **级别校验**：若请求级别不在 `SUPPORTED_LEVELS` 列表中，抛出 `ValueError` 异常，API 返回 400 错误
- **存在性检查**：若 `(event_id, evidence_id)` 键不存在，抛出 `KeyError` 异常，API 返回 404 错误
- **过期检查**：若条目已过期（`expires_at <= current_time`），删除条目并抛出 `KeyError`
- **级别过滤**：根据 level 构造 payload，高级别自动包含低级别字段

这种分层检索设计使得中心智能体可以根据分析阶段按需获取证据，避免在轻量研判场景下传输大量不必要的数据。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L26-L77), [main.py](edge-agent/app/main.py#L379-L432), [main.py](edge-agent/app/main.py#L813-L838)

## 中心端按需拉取决策

中心智能体在案件复核流程（review_case）中需要判断是否从边缘拉取更多证据。这一决策基于两个维度的信号强度评估：**边缘分类置信度**和**轻量证据丰富度**。决策逻辑封装在 `_should_request_context` 方法中，遵循保守原则——当信号不足时优先拉取证据。

### 信号强度评估规则

| 评估维度 | 判断条件 | 触发拉取 | 说明 |
|----------|----------|----------|------|
| 边缘标签 | `edge_label` 属于 `{"unknown", "other", "uncertain", "unclassified"}` | ✓ | 低信号标签表明边缘判断不确信，需要中心补充分析 |
| 轻量证据 | `lightweight_evidence` 中有效信号数量 < 2 | ✓ | 信号过少不足以支撑高置信度裁决 |
| LLM 分析结果 | `analysis.requires_more_context == True` | ✓ | 大模型主动请求更多上下文 |

轻量证据信号计数逻辑统计 `lightweight_evidence` 对象中所有字段的非空值数量：列表类型按元素计数，字典类型按键计数，标量类型非空即计数。这种启发式方法确保了复杂嵌套结构的信号评估。

### 请求级别选择策略

当决策确定需要拉取证据时，中心智能体选择 `available_levels` 列表中的第一个级别，通常是 `summary_plus`。这一策略基于以下考量：

- **最小化初始开销**：首次拉取使用最轻量级别，若仍不足以判断，可通过重新请求高级别证据
- **避免过度拉取**：许多案件在 summary 级别即可完成裁决，无需传输详细证据
- **未来扩展空间**：保留根据分析结果动态选择更高级别的可能性（当前实现暂未使用）

请求通过 EdgeClient.request_context 方法发送，携带 `edge_id`、`event_id`、`evidence_id` 和 `level` 四个参数。成功获取证据后，中心在案件时间轴中记录 `context_requested` 事件，包含拉取原因和响应数据，为后续审计提供追踪线索。

Sources: [review_loop.py](central-agent/app/review_loop.py#L95-L165), [review_loop.py](central-agent/app/review_loop.py#L225-L253), [review_loop.py](central-agent/app/review_loop.py#L282-L363)

## 双向契约保障机制

Retrieval Handle 机制的可靠性依赖端云双边契约的严格履行。边缘智能体必须保证 Handle 真实有效且缓存数据未过期，中心智能体必须保证拉取请求的合法性和级别正确性。任何一方的契约违约都会导致证据拉取失败，进而影响案件分析质量。

### 边缘端契约责任

| 责任项 | 实现机制 | 失败后果 |
|--------|----------|----------|
| Handle 真实性 | `evidence_id` 与缓存写入时使用相同值，确保索引一致性 | 中心请求时返回 404 |
| 缓存时效性 | TTL 默认 900 秒，过期自动清理 | 中心请求时返回 404 |
| 级别完整性 | `available_levels` 必须反映实际存储的数据层级 | 中心请求不支持级别时返回 400 |
| 安全边界 | 缓存数据不得包含原始 pcap/payload/raw bytes | 违反[端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian) |

### 中心端契约责任

| 责任项 | 实现机制 | 失败后果 |
|--------|----------|----------|
| 级别合法性 | `level` 参数必须在 `SUPPORTED_LEVELS` 范围内 | 边缘返回 400 错误 |
| 去重保护 | 通过 `_context_request_is_pending` 检查避免重复请求 | 资源浪费、边缘负载增加 |
| 超时控制 | EdgeClient 配置 `EDGE_CLIENT_TIMEOUT_SECONDS`（默认 10 秒） | 请求挂起、复核流程阻塞 |
| 安全验证 | `edge_id` 必须符合 `SAFE_EDGE_ID_RE` 格式，`evidence_id` 需经过 `_validate_token` 清洗 | 注入攻击风险 |

去重保护机制通过检查案件时间轴中最近的 `context_requested` 事件，判断是否存在针对同一 `(event_id, evidence_id)` 组合的未完成请求。若在最新请求之后没有 `event_ingested`/`context_received`/`context_attached` 事件，说明请求仍在处理中，应避免重复发起。

Sources: [edge_client.py](central-agent/app/edge_client.py#L19-L84), [review_loop.py](central-agent/app/review_loop.py#L293-L348), [security.py](central-agent/app/security.py)

## API 接口规范

### 边缘端证据拉取 API

**端点**：`GET /api/v1/events/{event_id}/context`

**请求参数**：
- `event_id` (路径参数)：事件唯一标识
- `evidence_id` (查询参数)：证据缓存条目标识
- `level` (查询参数)：证据级别，可选值为 `summary_plus`、`evidence_plus`、`correlated_flows`、`raw_window`

**成功响应** (200 OK)：
```json
{
  "event_id": "event-001",
  "evidence_id": "evidence-001",
  "level": "evidence_plus",
  "payload": {
    "summary": {"headline": "DNS Tunneling", "risk_level": "high"},
    "evidence": {"five_tuple": {...}, "traffic_tokens": [...]}
  }
}
```

**错误响应**：
- **400 Bad Request**：`level` 参数无效
  ```json
  {"error_code": "INVALID_CONTEXT_LEVEL", "message": "Unsupported level `invalid`."}
  ```
- **404 Not Found**：证据不存在或已过期
  ```json
  {"error_code": "EVIDENCE_NOT_FOUND", "message": "No cached evidence for event_id=xxx, evidence_id=yyy."}
  ```

### 中心端证据请求流程

中心智能体通过 EdgeClient 发起证据拉取请求，完整流程包括参数验证、URL 构造、请求发送和响应处理四个阶段。参数验证阶段确保 `edge_id` 符合安全正则 `^[A-Za-z0-9_-]{1,128}$`，`event_id` 和 `evidence_id` 经过 `_validate_token` 清洗以防止路径注入。请求失败时统一抛出 HTTPException，错误码区分网络故障（`EDGE_CONTEXT_FETCH_FAILED`）和响应格式错误（`EDGE_CONTEXT_INVALID_RESPONSE`）。

Sources: [main.py](edge-agent/app/main.py#L812-L838), [edge_client.py](central-agent/app/edge_client.py#L19-L84), [api_specs.md](docs/references/api_specs.md#L326-L348)

## 测试覆盖要点

证据级别机制的测试覆盖了四个核心场景：**级别隔离正确性**、**TTL 过期行为**、**参数校验安全性**、**端云协作完整性**。每个场景通过独立的测试函数验证，确保契约责任的严格执行。

### 边缘端测试场景

| 测试场景 | 验证点 | 测试方法 |
|----------|--------|----------|
| 级别隔离 | 各级别返回数据符合包含关系定义 | 分别请求四个级别，验证 payload 字段存在性 |
| TTL 过期 | 过期条目自动清理，访问时抛出 KeyError | 修改 `time_source` 模拟时间推进，验证过期行为 |
| 参数校验 | 不支持的 level 抛出 ValueError | 请求 `unknown` 级别，期望抛出异常 |
| 缓存清理 | put 操作时自动清理过期条目 | 插入多个条目，推进时间后插入新条目，验证旧条目被删除 |

### 中心端测试场景

| 测试场景 | 验证点 | 测试方法 |
|----------|--------|----------|
| Handle 提取 | 从 Event Package 正确提取 retrieval_handle | 模拟事件数据，验证提取的 evidence_id 和 available_levels |
| 级别选择 | 选择 available_levels[0] 作为请求级别 | Mock EdgeClient，验证请求参数 |
| 去重保护 | 不重复请求相同 (event_id, evidence_id) | 构造包含 pending 请求的时间轴，验证请求被阻止 |
| 信号评估 | 低信号标签触发证据拉取 | 构造 `unknown` 标签事件，验证拉取被触发 |

测试套件通过 Mock 对象隔离外部依赖（如 EdgeClient、EvidenceCache），确保单元测试的独立性和可重复性。时间相关测试使用可注入的 `time_source` 参数，避免测试间的状态污染。

Sources: [test_evidence_cache.py](edge-agent/tests/test_evidence_cache.py#L1-L104), [test_review_loop.py](central-agent/tests/test_review_loop.py#L17-L98), [test_review_loop.py](central-agent/tests/test_review_loop.py#L115-L137)

## 性能与安全考量

### 性能优化策略

**带宽优化**：四级证据级别设计使得 90% 以上的案件在 summary_plus 级别即可完成裁决，避免了全量证据传输。只有边缘置信度低或信号不足的案件才会触发 evidence_plus 或更高级别拉取，将跨网络传输量控制在合理范围。

**缓存效率**：EvidenceCache 使用字典存储，读写时间复杂度均为 O(1)。单条缓存条目包含四个级别的全部数据，通过字段过滤实现级别隔离，避免了多副本存储的内存开销。过期清理采用惰性删除策略，仅在 put 和 get 操作时触发检查，避免了定时清理的 CPU 开销。

**并发安全**：EvidenceCache 使用 `threading.Lock` 保护 `_items` 字典的并发访问，确保多线程环境下的数据一致性。锁的粒度控制在单个方法级别，put 和 get 操作互不阻塞，仅在写入字典时短暂持锁。

### 安全边界约束

**数据边界**：缓存数据和 Event Package 严格遵守[端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian)，禁止存储或传输原始 pcap 文件、未脱敏 payload、原始 packet bytes 等敏感数据。retrieval_handle 的设计本质上是元数据句柄，不包含实际流量内容，进一步降低了泄露风险。

**参数清洗**：EdgeClient 在构造请求 URL 前对 `edge_id`、`event_id`、`evidence_id` 进行严格校验。`edge_id` 必须匹配 `^[A-Za-z0-9_-]{1,128}$` 正则，防止路径遍历和注入攻击。字符串参数通过 `_validate_token` 方法去除危险字符，确保 URL 安全。

**访问控制**：边缘 API 不实现额外的身份认证机制，依赖网络边界安全（如 [服务通信白名单](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)）限制访问来源。未来可扩展为基于 JWT 的边缘认证，在 retrieval handle 中嵌入短期访问令牌。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L13-L23), [edge_client.py](central-agent/app/edge_client.py#L166-L200), [security.py](central-agent/app/security.py)

## 与其他机制的协作关系

Retrieval Handle 机制不是孤立存在的，它与其他端云协作机制紧密配合，共同构成了完整的证据管理与案件分析体系。

### 与 Event Package 的关系

Event Package 是边缘上报事件的标准载体，retrieval_handle 作为其中的一个字段，提供了证据拉取的"句柄"。两者的分工明确：Event Package 携带轻量级信息（lightweight_evidence、local_context），用于快速研判和关联分析；Retrieval Handle 提供证据拉取能力，用于深度分析时的按需补充。详细信息参考 [Event Package 结构定义](25-event-package-jie-gou-ding-yi)。

### 与案件复核流程的关系

在[案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)中，Retrieval Handle 是中心智能体获取增强证据的唯一途径。ReviewLoop 的 review_case 方法在评估案件时，会根据边缘标签和轻量证据的信号强度决定是否拉取更多证据。若决定拉取，则通过 EdgeClient 调用边缘 API，获取的证据会附加到案件时间轴中，作为裁决依据的一部分。

### 与动作下发机制的关系

当中心智能体完成案件裁决并确认需要持续监控时，可通过[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)向边缘下发 `track_entity` 动作。Retrieval Handle 的 `supports_followup_tracking` 字段声明了边缘节点是否支持该动作，避免了下发不可用动作导致的资源浪费。