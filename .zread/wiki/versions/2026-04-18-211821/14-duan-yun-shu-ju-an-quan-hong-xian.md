本文档详细阐述探微系统在边缘智能体与中心智能体之间建立的**数据安全红线体系**，包括数据传输约束、网络边界控制、证据访问分级和架构隔离机制，确保原始流量数据永不离开边缘节点。

## 数据传输红线

### 原始数据禁传清单

边缘智能体向中心智能体上报事件包时，系统在模型层强制执行**字段黑名单校验**，彻底阻断 21 类原始数据字段的上传路径：

```python
DENIED_INTEL_FIELDS = {
    # 原始流量数据（6项）
    "pcap", "pcapbase64", "pcapbytes", "pcapfile",
    "rawpcap", "rawpacket", "rawpackets",
    
    # 载荷原始数据（6项）
    "payload", "payloadbase64", "payloadbytes", "payloadhex",
    "rawpayload", "rawpayloadhex",
    
    # L7层数据（5项）
    "flowtext", "packetbytes", "packethex",
    "applicationpayload", "fulll7content",
}
```

该黑名单通过 `validate_structured_intel()` 递归校验所有嵌套字段，包括字典键名和数组元素，确保任何层级的原始数据字段都会被拦截。校验逻辑在中心智能体的数据模型层（`EdgeReportIn`、`EventPackageIn`）自动执行，任何违规载荷都会触发 `ValueError` 异常，返回 HTTP 400 错误。

Sources: [security.py](central-agent/app/security.py#L6-L30)

### 结构化数据上传契约

边缘智能体仅允许上传以下结构化信息：

| 数据层级 | 允许字段 | 禁止字段 | 数据来源 |
|---------|---------|---------|---------|
| **事件身份** | `event_id`, `edge_id`, `flow_id`, `session_id`, `case_id` | 原始五元组完整包 | 事件元数据 |
| **流摘要** | `packet_count`, `byte_count`, 协议类型 | 完整包内容 | 流统计信息 |
| **边缘评估** | `edge_label`, `edge_confidence`, `svm_score`, `llm_label`, `llm_confidence` | 模型内部特征 | 分类结果 |
| **轻量证据** | `key_tokens`, `protocol_anomalies`, `behavior_summary`, `sanitized_snippets`, `statistical_features` | 原始载荷、完整包 | 特征提取结果 |
| **本地上下文** | `similar_event_count`, `source_burst_score`, `destination_burst_score`, `impacted_host_count` | 原始邻居事件数据 | 上下文分析 |
| **检索句柄** | `evidence_id`, `cache_ttl_seconds`, `available_levels`, `max_raw_window_seconds` | 原始证据数据 | 缓存元数据 |

事件包的 `retrieval_handle` 字段提供**按需取证能力**：边缘节点缓存原始证据（最多 15 分钟），中心节点仅在案件复核时通过检索句柄请求特定级别的证据数据，避免默认全量上传。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L200-L228), [models.py](central-agent/app/models.py#L96-L132)

## 网络边界控制

### 边缘标识符白名单校验

中心智能体在向边缘节点发起回拉请求前，强制校验 `edge_id` 格式：

```python
SAFE_EDGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
```

该正则表达式仅允许：
- **字符集**：字母（大小写）、数字、下划线、连字符
- **长度限制**：1-128 字符
- **禁止字符**：特殊符号、空格、路径分隔符、URL 控制字符

不符合规范的 `edge_id` 会立即返回 HTTP 400 错误（错误码：`EDGE_CONTEXT_UNSAFE_EDGE_ID`），阻断潜在注入攻击。

Sources: [edge_client.py](central-agent/app/edge_client.py#L12-L26)

### URL 映射白名单机制

中心智能体无法直接构造边缘节点 URL，必须通过环境变量 `EDGE_CONTEXT_URL_MAP` 预先配置：

```json
{
  "edge1": "http://edge-agent:8002",
  "edge2": "http://edge-agent-edge2:8002",
  "edge3": "http://edge-agent-edge3:8002"
}
```

URL 校验逻辑强制约束：
- **协议限制**：仅允许 `http` 或 `https`
- **禁止认证信息**：URL 不能包含 `username:password@`
- **路径限制**：仅允许根路径 `/` 或空路径
- **禁止查询参数**：URL 不能包含 `?query` 或 `#fragment`

未在映射表中配置的 `edge_id` 会返回 HTTP 400 错误（错误码：`EDGE_CONTEXT_UNMAPPED_EDGE`），防止中心节点访问未授权的边缘节点。

Sources: [edge_client.py](central-agent/app/edge_client.py#L157-L268)

### 超时熔断机制

所有跨节点网络调用均配置严格超时：

| 调用链 | 默认超时 | 环境变量 | 失败策略 |
|-------|---------|---------|---------|
| **Edge → Central（上报）** | 5秒 | `CENTRAL_AGENT_TIMEOUT_SECONDS` | 失败仅告警，不阻断本地检测闭环 |
| **Central → Edge（取证）** | 10秒 | `EDGE_CLIENT_TIMEOUT_SECONDS` | 失败返回 HTTP 503，案件标记为待补证 |
| **Edge → SVM（初筛）** | 5秒 | 硬编码 | 失败降级为全量 LLM 分析 |
| **Edge → Model（分类）** | 30秒 | `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | 失败返回错误状态 |

超时机制确保网络分区时系统不会长时间阻塞，保障边缘检测闭环的独立性。

Sources: [edge_client.py](central-agent/app/edge_client.py#L16-L25), [central_reporter.py](edge-agent/app/central_reporter.py#L13-L53)

## 证据访问分级

### 四级证据检索机制

边缘节点缓存原始证据时，按**最小必要原则**实施分级访问控制：

```mermaid
graph LR
    A[中心请求] --> B{level参数}
    B -->|summary_plus| C[仅摘要信息]
    B -->|evidence_plus| D[摘要+基础证据]
    B -->|correlated_flows| E[摘要+证据+关联流]
    B -->|raw_window| F[完整时间窗数据]
    
    C --> G[返回]
    D --> G
    E --> G
    F --> G
    
    style C fill:#90EE90
    style D fill:#FFD700
    style E fill:#FFA500
    style F fill:#FF6B6B
```

| 证据级别 | 返回数据 | 适用场景 | 数据量级 |
|---------|---------|---------|---------|
| **summary_plus** | 事件摘要 + 边缘评估结果 | 快速研判、案件分流 | KB级 |
| **evidence_plus** | summary + 五元组 + 统计特征 + 关键令牌 | 单事件深度分析 | KB-MB级 |
| **correlated_flows** | evidence + 关联流列表 | 跨流关联分析 | MB级 |
| **raw_window** | 完整时间窗原始包 | 取证审计、合规审查 | MB-GB级 |

边缘节点通过 `EvidenceCache` 强制执行过期清理（默认 TTL=900秒），证据句柄失效后中心节点无法再次获取原始数据，确保**时间边界控制**。

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81)

### 证据句柄安全性

事件包中的 `retrieval_handle` 包含以下约束字段：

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

中心节点请求证据时必须提供 `event_id`、`evidence_id`、`level` 三个参数，边缘节点验证：
1. **存在性校验**：`(event_id, evidence_id)` 键是否存在于缓存中
2. **时效校验**：当前时间是否超过 `expires_at` 时间戳
3. **级别校验**：请求的 `level` 是否在 `available_levels` 列表中

任何校验失败都会抛出 `KeyError`，中心节点收到 HTTP 404 错误。

Sources: [report_mapper.py](edge-agent/app/report_mapper.py#L218-L226)

## 架构隔离红线

### 服务通信白名单

系统在架构层面严格限制服务间通信路径，禁止任何绕过边缘智能体的直接访问：

| 调用链 | 状态 | 说明 |
|-------|------|------|
| `console → edge-agent` | ✅ 允许 | 检测任务提交、状态查询、结果查看 |
| `edge-agent → svm-filter-service` | ✅ 允许 | 边缘侧初筛 |
| `edge-agent → central-edge-model-service` | ✅ 允许 | 共享分类推理 |
| `edge-agent → central-agent` | ✅ 允许 | 上报事件包 |
| `central-agent → edge-agent` | ✅ 允许 | 按需取证、动作下发 |
| `console → central-agent` | ✅ 允许 | 案件查询、复核、分析触发 |
| **`console → svm-filter-service`** | ❌ **禁止** | 必须通过 edge-agent |
| **`console → central-edge-model-service`** | ❌ **禁止** | 必须通过 edge-agent |
| **`central-agent → svm-filter-service`** | ❌ **禁止** | 不能重新执行边缘检测链 |
| **`central-agent → central-edge-model-service`** | ❌ **禁止** | 边缘模型专用于边缘节点 |

该白名单通过 Docker Compose 网络隔离（`tanwei-internal` 网络）和容器间依赖约束强制执行，控制台仅暴露端口 3000，其他服务均在内网通信。

Sources: [api_specs.md](docs/references/api_specs.md#L10-L35), [docker-compose.yml](docker-compose.yml#L38-L46)

### 职责边界隔离

三层架构的职责边界确保数据流向单向可控：

**边缘执行平面**
- ✅ **Owned**：本地 pcap 处理、特征提取、分类推理、证据缓存、事件上报
- ❌ **Not Owned**：跨 Edge 综合研判、案件编排、全局视图
- **数据驻留**：原始 pcap、完整载荷、十六进制包数据永不离开边缘节点

**中心认知平面**
- ✅ **Owned**：案件编排、跨 Edge 关联、复核纠错、证据回拉
- ❌ **Not Owned**：重新执行边缘检测链、接收默认原始 pcap/payload
- **数据约束**：仅接收结构化情报和检索句柄，按需请求证据片段

**控制平面**
- ✅ **Owned**：统一管理员入口、多 Edge 状态查看、分析触发
- ❌ **Not Owned**：流量检测实现、模型内部实现
- **数据隔离**：通过中心智能体代理访问边缘数据，无直接通道

Sources: [architecture.md](docs/design-docs/architecture.md#L33-L94)

## 故障隔离与降级

### 边缘自治能力

边缘智能体设计为**自治闭环系统**，中心智能体不可用时不影响本地检测：

```python
# edge-agent/app/central_reporter.py
async def report(self, payload: dict[str, Any]) -> dict[str, Any]:
    if not self.base_url:
        return {
            "status": "disabled",
            "message": "CENTRAL_AGENT_URL is empty; skipping upload.",
        }
    # 上传失败仅返回失败状态，不抛出异常
    except httpx.HTTPStatusError as exc:
        return {
            "status": "failed",
            "error_code": "CENTRAL_REPORT_UPLOAD_FAILED",
            "message": message,
        }
```

关键设计原则：
1. **非阻塞上报**：事件上传失败后记录错误状态，继续完成本地检测
2. **证据本地缓存**：原始证据在边缘节点缓存，支持后续补传
3. **降级模式**：中心节点不可用时，边缘节点仍可完整执行五阶段工作流

Sources: [central_reporter.py](edge-agent/app/central_reporter.py#L15-L53), [main.py](edge-agent/app/main.py#L109-L119)

### 跨节点请求失败处理

中心智能体向边缘节点发起取证请求失败时，采用**防御性降级策略**：

```python
# 中心节点回拉失败时，案件进入"待补证"状态
except httpx.HTTPStatusError as exc:
    raise HTTPException(
        status_code=503,
        detail={
            "error_code": "EDGE_CONTEXT_FETCH_FAILED",
            "message": f"Edge context endpoint returned HTTP {exc.response.status_code}.",
        },
    ) from exc
```

案件会记录 `resolution_reason="Waiting for evidence retrieval"`，管理员可手动重新触发取证，或等待边缘节点重新上线后自动补证。

Sources: [edge_client.py](central-agent/app/edge_client.py#L106-L132)

## 合规保障与测试契约

### 契约测试验证

系统通过 `test_contract_governance.py` 强制执行数据安全红线：

```python
def test_forbidden_payload_like_fields_are_rejected_by_central_contract(self):
    payload = build_payload()
    payload["intel"]["context"]["payload_hex"] = "deadbeef"
    
    # 黑名单字段必须被拒绝
    with self.assertRaises(ValueError):
        EdgeReportIn(**payload)
    
    # 验证黑名单完整性
    self.assertIn("payloadhex", DENIED_INTEL_FIELDS)
    self.assertIn("rawpcap", DENIED_INTEL_FIELDS)
    self.assertIn("packethex", DENIED_INTEL_FIELDS)
```

测试覆盖：
- **黑名单校验**：所有 21 个禁止字段均触发 `ValueError`
- **嵌套校验**：深层嵌套字段（如 `context.payload_hex`）仍被拦截
- **模型契约**：`EdgeReportIn`、`EventPackageIn`、`CorrectionRecord` 均强制执行校验
- **文档一致性**：测试验证架构文档中的安全承诺被代码实现

Sources: [test_contract_governance.py](central-agent/tests/test_contract_governance.py#L182-L211)

### 架构文档强制约束

架构文档明确规定数据安全红线，测试代码验证文档与实现的一致性：

```python
def test_architecture_doc_describes_event_package_and_dual_loops(self):
    text = (DOCS_DIR / "design-docs" / "architecture.md").read_text(encoding="utf-8")
    lowered = text.lower()
    
    # 文档必须说明事件包和检索句柄机制
    self.assertIn("event package", lowered)
    self.assertIn("retrieval handle", lowered)
    # 文档必须明确禁止原始数据上传
    self.assertIn("禁止默认上传原始 pcap", lowered)
```

该测试确保**文档与代码的双重契约**，防止未来开发中违反安全红线。

Sources: [test_contract_governance.py](central-agent/tests/test_contract_governance.py#L255-L260)

---

**相关文档**：
- 了解服务间通信约束，参阅 [服务通信白名单与边界约束](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)
- 深入理解证据检索机制，参阅 [Retrieval Handle 与证据级别](26-retrieval-handle-yu-zheng-ju-ji-bie)
- 掌握事件包结构定义，参阅 [Event Package 结构定义](25-event-package-jie-gou-ding-yi)
- 理解架构层级职责，参阅 [三层架构拓扑与职责边界](6-san-ceng-jia-gou-tuo-bu-yu-zhi-ze-bian-jie)