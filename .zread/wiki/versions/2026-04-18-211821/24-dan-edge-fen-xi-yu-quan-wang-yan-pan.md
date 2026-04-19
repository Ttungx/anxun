中心智能体提供两套互补的分析 API，分别针对**单 Edge 深度诊断**和**全网关联研判**场景。这两套 API 将边缘侧的结构化情报聚合后，委托外部 LLM 进行语义分析与威胁叙事生成，是探微系统从"检测"走向"研判"的关键能力接口。它们在三层架构中位于**中心认知平面**，向上承接控制台的查询请求，向下只消费边缘侧已脱敏的结构化情报，严格遵守"无原始流量上云"的数据安全红线。

Sources: [main.py](central-agent/app/main.py#L257-L323), [architecture.md](docs/design-docs/architecture.md#L80-L94)

## API 端点总览

| 端点 | 作用范围 | 分析维度 | 典型场景 |
|------|----------|----------|----------|
| `POST /api/v1/edges/{edge_id}/analyze` | 单个 Edge | 本地威胁叙事、优先级排序 | 边缘节点健康检查、单点威胁深入调查 |
| `POST /api/v1/network/analyze` | 全网或指定 Edge 集合 | 跨 Edge 关联、协同攻击模式识别 | APT 横向移动分析、全网威胁态势研判 |

**核心设计原则**：两个端点共享相同的 LLM 分析流程，仅在数据聚合范围上有所差异。全网研判可以指定特定 Edge 集合，实现灵活的分析边界控制。

Sources: [main.py](central-agent/app/main.py#L257-L323), [api_specs.md](docs/references/api_specs.md#L121-L128)

## 单 Edge 分析接口

### 请求规范

```http
POST /api/v1/edges/{edge_id}/analyze
Content-Type: application/json
```

请求体参数：

| 参数 | 类型 | 默认值 | 约束 | 说明 |
|------|------|--------|------|------|
| `question` | string | `"Summarize the most important risks and response priorities for this edge."` | 非空，自动 trim | 分析问题，驱动 LLM 的推理焦点 |
| `instructions` | string | `""` | 自动 trim | 补充指令，用于定制分析上下文 |
| `max_reports` | int | 5 | 1 ≤ value ≤ 50 | 从该 Edge 归档报告中读取的最大数量 |

Sources: [models.py](central-agent/app/models.py#L217-L228), [main.py](central-agent/app/main.py#L257-L286)

### 执行流程

```mermaid
sequenceDiagram
    participant Console as 控制台
    participant Central as Central Agent
    participant Store as SQLite Store
    participant LLM as External LLM

    Console->>Central: POST /api/v1/edges/{edge_id}/analyze
    Note over Central: 验证 edge_id 与请求参数
    
    Central->>Store: list_reports(edge_id, limit=max_reports)
    Store-->>Central: 返回该 Edge 最新 N 份报告
    
    alt 无报告数据
        Central-->>Console: 404 EDGE_REPORT_NOT_FOUND
    end
    
    Central->>Central: 构建 intel_bundle<br/>包含 edge_id、instructions、<br/>report_count、reports 列表
    
    Central->>LLM: analyze(scope="edge", question, intel_bundle)
    Note over LLM: 系统提示词：<br/>"Tanwei central analyst"<br/>"Only structured security intelligence"<br/>"Never assume raw packet payloads"
    LLM-->>Central: {provider_response_id, model, analysis}
    
    Central->>Central: 构建响应<br/>生成 analysis_id<br/>提取 source_reports 引用
    
    Central-->>Console: AnalysisResponse
    Note over Console: 展示 summary、findings、<br/>recommended_actions、confidence_notes
```

**关键实现细节**：

1. **报告查询策略**：按 `reported_at DESC, received_at DESC` 排序，确保分析基于最新情报 [storage.py:640-L652](central-agent/app/storage.py#L640-L652)
2. **Intel Bundle 结构**：包含 `edge_id`、`instructions`、`report_count`、`reports` 四个字段，报告内容取自数据库中的 `report_json` 字段 [main.py:269-L274](central-agent/app/main.py#L269-L274)
3. **Source Reports 引用**：响应中包含 `source_reports` 数组，每项包含 `report_id`、`edge_id`、`reported_at`、`source`，用于追溯分析依据 [main.py:333-L342](central-agent/app/main.py#L333-L342)

Sources: [main.py](central-agent/app/main.py#L257-L286), [storage.py](central-agent/app/storage.py#L640-L652)

### 响应结构

```json
{
  "analysis_id": "uuid-string",
  "scope": "edge",
  "edge_id": "edge-beijing-01",
  "edge_ids": ["edge-beijing-01"],
  "analyzed_report_count": 5,
  "provider_response_id": "chatcmpl-abc123",
  "model": "gpt-4o-mini",
  "analysis": {
    "summary": "该边缘节点在过去2小时内检测到3起可疑DNS隧道行为...",
    "findings": [
      {"threat": "DNS Tunneling", "confidence": 0.89, "evidence": "..."},
      {"threat": "C2 Beacon", "confidence": 0.76, "evidence": "..."}
    ],
    "recommended_actions": [
      "阻断目标域名 evil.example.com",
      "隔离受影响主机 workstation-7"
    ],
    "confidence_notes": "基于多份报告的一致性判断，置信度较高"
  },
  "source_reports": [
    {
      "report_id": "report-001",
      "edge_id": "edge-beijing-01",
      "reported_at": "2026-04-14T10:00:00Z",
      "source": "edge-agent"
    }
  ]
}
```

**响应字段语义**：

- `scope` 固定为 `"edge"`，标识分析范围
- `analysis_id` 为 UUID，用于追踪单次分析请求
- `analysis` 为 LLM 返回的结构化 JSON，包含 `summary`、`findings`、`recommended_actions`、`confidence_notes` 四个必选字段

Sources: [models.py](central-agent/app/models.py#L292-L301), [llm_client.py](central-agent/app/llm_client.py#L143-L148)

## 全网研判接口

### 请求规范

```http
POST /api/v1/network/analyze
Content-Type: application/json
```

请求体参数：

| 参数 | 类型 | 默认值 | 约束 | 说明 |
|------|------|--------|------|------|
| `edge_ids` | array | `[]` (全网) | 元素非空、去重 | 指定分析的 Edge 集合，空数组表示全网所有 Edge |
| `question` | string | `"Compare edges, identify correlated risks, and recommend network-wide response priorities."` | 非空，自动 trim | 分析问题，驱动 LLM 进行跨 Edge 关联推理 |
| `instructions` | string | `""` | 自动 trim | 补充指令，用于定制分析上下文 |
| `max_reports_per_edge` | int | 3 | 1 ≤ value ≤ 20 | 每个 Edge 最多读取的报告数量 |

Sources: [models.py](central-agent/app/models.py#L230-L256), [main.py](central-agent/app/main.py#L289-L323)

### 执行流程

```mermaid
sequenceDiagram
    participant Console as 控制台
    participant Central as Central Agent
    participant Store as SQLite Store
    participant LLM as External LLM

    Console->>Central: POST /api/v1/network/analyze
    Note over Console: 可选：edge_ids=["edge1","edge3"]
    
    alt 指定了 edge_ids
        Central->>Central: 使用请求中的 edge_ids 列表
    else 未指定 edge_ids
        Central->>Store: list_edges()
        Store-->>Central: 返回所有已注册 Edge 的 edge_id
    end
    
    loop 每个 edge_id
        Central->>Store: list_reports(edge_id, limit=max_reports_per_edge)
        Store-->>Central: 该 Edge 的最新 N 份报告
    end
    
    alt 无任何报告数据
        Central-->>Console: 404 NETWORK_REPORTS_NOT_FOUND
    end
    
    Central->>Central: 构建 intel_bundle<br/>包含 edge_count、edges 字典<br/>每个 edge_id 映射到其报告列表
    
    Central->>LLM: analyze(scope="network", question, intel_bundle)
    Note over LLM: 系统提示词强调：<br/>"Receive structured security intelligence<br/>from multiple edge deployments"<br/>"Return strict JSON"
    LLM-->>Central: {provider_response_id, model, analysis}
    
    Central->>Central: 构建响应<br/>flattened_reports 提取所有报告引用
    
    Central-->>Console: AnalysisResponse
    Note over Console: 展示跨 Edge 关联发现、<br/>协同攻击模式、全网响应建议
```

**关键实现细节**：

1. **Edge ID 解析逻辑**：若 `edge_ids` 为空数组，调用 `store.list_edges()` 获取所有已注册 Edge；若指定，则严格按列表过滤 [storage.py:668-L679](central-agent/app/storage.py#L668-L679)
2. **Intel Bundle 结构差异**：全网研判的 `intel_bundle` 不包含 `edge_id`，而是使用 `edge_count` 和 `edges` 字典，字典键为 `edge_id`，值为该 Edge 的报告列表 [main.py:305-L312](central-agent/app/main.py#L305-L312)
3. **空 Edge 过滤**：如果某个 Edge 没有报告数据，不会出现在最终的 `report_map` 中，也不会计入 `analyzed_report_count` [storage.py:677-L678](central-agent/app/storage.py#L677-L678)

Sources: [main.py](central-agent/app/main.py#L289-L323), [storage.py](central-agent/app/storage.py#L668-L679)

### 响应结构

```json
{
  "analysis_id": "uuid-string",
  "scope": "network",
  "edge_id": null,
  "edge_ids": ["edge-beijing-01", "edge-shanghai-02", "edge-guangzhou-03"],
  "analyzed_report_count": 9,
  "provider_response_id": "chatcmpl-def456",
  "model": "gpt-4o-mini",
  "analysis": {
    "summary": "全网共发现 3 个 Edge 存在关联威胁信号，疑似同一攻击组织的横向移动...",
    "findings": [
      {
        "pattern": "Lateral Movement",
        "edges": ["edge-beijing-01", "edge-shanghai-02"],
        "confidence": 0.87,
        "evidence": "共享 IOC: dns://evil.example.com，共享身份: host_id:workstation-7"
      }
    ],
    "recommended_actions": [
      "全网协同阻断 IOC 列表",
      "对共享身份主机进行隔离调查",
      "启动全量流量捕获以溯源攻击路径"
    ],
    "confidence_notes": "跨 Edge 信号一致性高，时间窗在 4 分钟内，高度疑似协同攻击"
  },
  "source_reports": [
    {
      "report_id": "report-001",
      "edge_id": "edge-beijing-01",
      "reported_at": "2026-04-14T10:00:00Z",
      "source": "edge-agent"
    }
  ]
}
```

**与单 Edge 分析的差异**：

- `scope` 固定为 `"network"`
- `edge_id` 为 `null`，使用 `edge_ids` 数组列出所有参与的 Edge
- `analysis.findings` 可能包含 `edges` 字段，标识发现跨 Edge 关联

Sources: [models.py](central-agent/app/models.py#L292-L301), [test_central_agent_api.py](central-agent/tests/test_central_agent_api.py#L308-L343)

## LLM 分析流程详解

两套 API 共享 `ExternalLLMClient.analyze()` 方法，其核心流程如下：

### 系统提示词

```text
You are the Tanwei central analyst. 
You receive only structured security intelligence from multiple edge deployments. 
Never assume access to raw packet payloads. 
Return strict JSON with keys: summary, findings, recommended_actions, confidence_notes.
```

**设计意图**：

1. **身份定位**：明确为"中心分析师"，处理来自多个边缘节点的情报
2. **数据边界**：强调"只接收结构化情报"、"不假设访问原始包载荷"，强化安全红线
3. **输出约束**：强制返回包含四个键的 JSON 对象，确保下游可解析

Sources: [llm_client.py](central-agent/app/llm_client.py#L37-L42)

### 用户提示词构造

用户提示词为 JSON 字符串，结构如下：

```json
{
  "scope": "edge|network",
  "question": "用户自定义或默认问题",
  "intel_bundle": {
    // 单 Edge 分析
    "edge_id": "edge-beijing-01",
    "instructions": "补充指令",
    "report_count": 5,
    "reports": [...]
    
    // 或全网研判
    "instructions": "补充指令",
    "edge_count": 3,
    "edges": {
      "edge-beijing-01": [...],
      "edge-shanghai-02": [...],
      "edge-guangzhou-03": [...]
    }
  }
}
```

Sources: [llm_client.py](central-agent/app/llm_client.py#L43-L50), [main.py:269-L274](central-agent/app/main.py#L269-L274), [main.py:305-L312](central-agent/app/main.py#L305-L312)

### 容错与降级机制

```python
def _parse_content(self, content: str) -> dict[str, Any]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        # 降级策略：将原始文本包装为 summary
        return {
            "summary": content,
            "findings": [],
            "recommended_actions": [],
            "confidence_notes": "The external model did not return valid JSON; raw_text contains the original answer."
        }
    
    if not isinstance(parsed, dict):
        # 降级策略：将非对象 JSON 转换为字符串 summary
        return {
            "summary": str(parsed),
            "findings": [],
            "recommended_actions": [],
            "confidence_notes": "The external model returned non-object JSON."
        }
    
    # 确保四个键存在，缺失则使用默认值
    return {
        "summary": parsed.get("summary", ""),
        "findings": parsed.get("findings", []),
        "recommended_actions": parsed.get("recommended_actions", []),
        "confidence_notes": parsed.get("confidence_notes", ""),
    }
```

**容错策略**：

1. **JSON 解析失败**：将原始文本作为 `summary`，其他字段置空，`confidence_notes` 记录降级原因
2. **非对象响应**：将整个响应转为字符串作为 `summary`
3. **字段缺失**：使用默认值（空字符串/空数组），确保响应结构一致

Sources: [llm_client.py](central-agent/app/llm_client.py#L124-L148)

## 配置与环境变量

### LLM 客户端配置

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `EXTERNAL_LLM_BASE_URL` | 无（必填） | LLM API 基础 URL，支持 OpenAI 兼容接口 |
| `EXTERNAL_LLM_API_KEY` | 无（必填） | API 密钥 |
| `EXTERNAL_LLM_MODEL` | `gpt-4o-mini` | 使用的模型名称 |
| `EXTERNAL_LLM_TIMEOUT_SECONDS` | `45` | 请求超时时间（秒） |

**配置验证**：在调用分析接口前，`llm_client.configured` 属性会检查 `base_url` 和 `api_key` 是否非空，未配置时返回 HTTP 503 错误，错误码为 `EXTERNAL_LLM_NOT_CONFIGURED` [llm_client.py:18-L20](central-agent/app/llm_client.py#L18-L20)。

Sources: [llm_client.py](central-agent/app/llm_client.py#L13-L16), [llm_client.py:28-L35](central-agent/app/llm_client.py#L28-L35)

## 错误响应规范

所有错误响应遵循统一结构：

```json
{
  "status": "error",
  "error_code": "ERROR_CODE",
  "message": "Human-readable error message"
}
```

### 单 Edge 分析错误码

| HTTP 状态码 | 错误码 | 触发场景 |
|-------------|--------|----------|
| 404 | `EDGE_REPORT_NOT_FOUND` | 指定的 Edge 无归档报告数据 |
| 503 | `EXTERNAL_LLM_NOT_CONFIGURED` | 未配置 LLM 基础 URL 或 API Key |
| 503 | `EXTERNAL_LLM_UNAVAILABLE` | LLM API 请求失败（网络错误、HTTP 错误） |
| 503 | `EXTERNAL_LLM_INVALID_RESPONSE` | LLM 响应格式无效（无 choices 字段） |

Sources: [main.py:261-L266](central-agent/app/main.py#L261-L266), [llm_client.py:73-L87](central-agent/app/llm_client.py#L73-L87)

### 全网研判错误码

| HTTP 状态码 | 错误码 | 触发场景 |
|-------------|--------|----------|
| 404 | `NETWORK_REPORTS_NOT_FOUND` | 指定的 Edge 集合（或全网）无任何归档报告数据 |
| 503 | 同单 Edge 分析 | LLM 相关错误 |

Sources: [main.py:296-L301](central-agent/app/main.py#L296-L301)

## 使用场景与最佳实践

### 场景一：边缘节点健康检查

```bash
# 快速查看单个 Edge 的威胁态势
curl -X POST http://central-agent:8003/api/v1/edges/edge-beijing-01/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are the top 3 threats detected in the last 24 hours?",
    "max_reports": 10
  }'
```

**最佳实践**：使用默认的 `max_reports=5` 即可获得足够的上下文，无需请求过多历史报告。

### 场景二：针对性威胁调查

```bash
# 调查特定威胁类型
curl -X POST http://central-agent:8003/api/v1/edges/edge-beijing-01/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Are there any signs of DNS tunneling or data exfiltration?",
    "instructions": "Focus on DNS queries with high entropy domain names and unusual query frequencies.",
    "max_reports": 20
  }'
```

**最佳实践**：通过 `instructions` 字段提供上下文线索，帮助 LLM 聚焦特定威胁模式。

### 场景三：全网协同攻击研判

```bash
# 分析全网所有 Edge 的关联威胁
curl -X POST http://central-agent:8003/api/v1/network/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Identify any coordinated attack patterns across the network.",
    "max_reports_per_edge": 5
  }'
```

**最佳实践**：全网研判默认 `max_reports_per_edge=3`，在复杂场景下可适当提高至 5-10。

### 场景四：指定 Edge 集合的关联分析

```bash
# 只分析北京和上海两个 Edge
curl -X POST http://central-agent:8003/api/v1/network/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "edge_ids": ["edge-beijing-01", "edge-shanghai-02"],
    "question": "Are these two edges experiencing the same attack campaign?",
    "max_reports_per_edge": 3
  }'
```

**最佳实践**：在已知部分 Edge 受影响时，使用 `edge_ids` 缩小分析范围，减少噪音和提高分析精度。

Sources: [test_central_agent_api.py:119-L171](central-agent/tests/test_central_agent_api.py#L119-L171), [test_central_agent_api.py:308-L343](central-agent/tests/test_central_agent_api.py#L308-L343)

## 架构约束与安全红线

### 数据安全边界

**严格禁止**：

- LLM 系统提示词明确声明 "Never assume access to raw packet payloads"
- Edge 上报的 Event Package 中 `retrieval_handle` 字段只包含元数据指针，不包含实际载荷
- Center 只向 Edge 请求结构化上下文（`summary_plus`、`evidence_plus`、`correlated_flows`、`raw_window` 四个级别），按需拉取

**允许上云的数据**：

- Edge 报告中的 `incidents`、`threats`、`statistics`、`metrics`、`tags`、`context` 字段
- Event Package 中的 `identity`、`flow_summary`、`edge_assessment`、`lightweight_evidence`、`local_context`

Sources: [llm_client.py:37-L42](central-agent/app/llm_client.py#L37-L42), [models.py:48-L71](central-agent/app/models.py#L48-L71), [models.py:102-L123](central-agent/app/models.py#L102-L123)

### 性能红线

| 指标 | 单 Edge 分析 | 全网研判 | 说明 |
|------|-------------|----------|------|
| 最大报告数 | 50 | 20 × Edge 数量 | 受 `max_reports` 和 `max_reports_per_edge` 约束 |
| LLM 超时 | 45 秒 | 45 秒 | 由 `EXTERNAL_LLM_TIMEOUT_SECONDS` 控制 |
| 数据库查询 | 单次 | Edge 数量次 | 全网研判对每个 Edge 执行一次查询 |

**降级策略**：当 LLM 不可用（返回 HTTP 503）时，控制台应提供友好的错误提示，引导用户稍后重试或联系运维。

Sources: [llm_client.py:13-L16](central-agent/app/llm_client.py#L13-L16), [storage.py:640-L652](central-agent/app/storage.py#L640-L652), [storage.py:668-L679](central-agent/app/storage.py#L668-L679)

## 与其他 API 的协作关系

单 Edge 分析和全网研判是**按需触发**的查询型 API，它们与以下 API 形成完整的威胁研判闭环：

- **`POST /api/v1/reports`**：Edge 上报结构化报告，为分析提供数据源 [main.py:119-L148](central-agent/app/main.py#L119-L148)
- **`POST /api/v1/events`**：Edge 上报 Event Package，建立案件并关联事件 [main.py:151-L181](central-agent/app/main.py#L151-L181)
- **`POST /api/v1/cases/{case_id}/review`**：对单个案件进行复核，可能触发上下文回拉和动作下发 [main.py:214-L217](central-agent/app/main.py#L214-L217)
- **`GET /api/v1/edges`**：列出所有 Edge 及其报告统计信息，辅助决定全网研判的 Edge 集合 [main.py:229-L231](central-agent/app/main.py#L229-L231)

**典型工作流**：

1. 控制台调用 `GET /api/v1/edges` 查看全网 Edge 列表
2. 运维人员选择感兴趣的 Edge，调用 `POST /api/v1/edges/{edge_id}/analyze` 进行单点诊断
3. 若发现跨 Edge 关联迹象，调用 `POST /api/v1/network/analyze` 进行全网研判
4. 结合研判结果，对相关案件调用 `POST /api/v1/cases/{case_id}/review` 执行复核闭环

Sources: [architecture.md:109-L119](docs/design-docs/architecture.md#L109-L119), [api_specs.md:252-L272](docs/references/api_specs.md#L252-L272)

## 下一步阅读

- **[案件查询与复核接口](23-an-jian-cha-xun-yu-fu-he-jie-kou)**：了解如何对分析结果进行复核闭环
- **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**：深入理解全网研判中跨 Edge 关联的底层机制
- **[证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)**：掌握复核过程中如何向 Edge 请求数据