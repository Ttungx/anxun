端云协作契约测试是保障边缘智能体与中心智能体之间数据交换、通信协议和部署架构一致性的核心验证机制。通过 Pydantic 模型校验、HTTP 状态码契约、安全字段黑名单和基础设施配置约束，确保端云协作在架构演进中保持向后兼容性与故障隔离能力。

## 契约测试架构概览

契约测试体系覆盖四个关键维度：**数据格式契约**（边缘到中心的数据结构验证）、**通信协议契约**（HTTP 接口状态码与响应体规范）、**安全约束契约**（原始流量数据禁止上传的红线机制）以及**基础设施契约**（容器构建上下文、环境变量一致性）。

```mermaid
graph TB
    subgraph EdgeAgent["Edge Agent"]
        EdgeReport["Edge Report Mapper<br/>(build_edge_report_payload)"]
        EventPackage["Event Package Builder<br/>(build_event_package)"]
        CentralReporter["Central Reporter<br/>(HTTP Client)"]
    end
    
    subgraph CentralAgent["Central Agent"]
        EdgeReportIn["EdgeReportIn<br/>(Pydantic Model)"]
        EventPackageIn["EventPackageIn<br/>(Pydantic Model)"]
        SecurityValidator["Security Validator<br/>(DENIED_INTEL_FIELDS)"]
        Storage["Report Store<br/>(SQLite Persistence)"]
    end
    
    subgraph ContractTests["Contract Tests"]
        DataFormat["test_contract_governance.py<br/>数据格式契约"]
        HTTPContract["test_central_reporter.py<br/>HTTP 通信契约"]
        Integration["test_pipeline_reporting.py<br/>端到端集成契约"]
        Infra["test_container_slimming_contracts.py<br/>基础设施契约"]
    end
    
    EdgeReport --> EdgeReportIn
    EventPackage --> EventPackageIn
    EdgeReportIn --> SecurityValidator
    EventPackageIn --> SecurityValidator
    SecurityValidator --> Storage
    CentralReporter -.->|"HTTP POST /api/v1/reports"| EdgeReportIn
    CentralReporter -.->|"HTTP POST /api/v1/events"| EventPackageIn
    
    DataFormat -.->|"验证 payload 结构"| EdgeReportIn
    DataFormat -.->|"验证安全约束"| SecurityValidator
    HTTPContract -.->|"Mock HTTP 响应"| CentralReporter
    Integration -.->|"全链路状态传递"| EdgeReport
    Infra -.->|"Docker 上下文约束"| CentralReporter
    
    style ContractTests fill:#e1f5fe
    style EdgeAgent fill:#f3e5f5
    style CentralAgent fill:#e8f5e9
```

契约测试的核心策略是**边缘生成、中心验证、双向隔离**：边缘智能体负责按契约规范构造 payload，中心智能体通过 Pydantic 模型进行严格校验，测试代码通过 Mock HTTP 响应和跨模块导入验证双边一致性。这种架构确保了边缘节点故障时中心可降级处理，中心服务不可达时边缘可本地缓存并异步上报。

Sources: [edge-agent/app/report_mapper.py](edge-agent/app/report_mapper.py#L1-L228), [central-agent/app/models.py](central-agent/app/models.py#L1-L200), [edge-agent/app/central_reporter.py](edge-agent/app/central_reporter.py#L1-L135)

## 数据格式契约验证

数据格式契约通过 Pydantic 模型在中心侧强制执行，边缘侧通过 `report_mapper.py` 将检测结果映射为符合契约的结构化数据。契约验证覆盖三个层次：字段级类型校验、嵌套对象结构约束、安全字段黑名单过滤。

### EdgeReportIn 契约结构

EdgeReportIn 是边缘周期性报告的顶层契约，要求 `edge_id`、`report_id`、`intel` 三个核心字段，其中 `intel` 包含 `schema_version`、`summary`、`threats`、`incidents`、`statistics`、`metrics` 等嵌套结构。模型配置 `extra="forbid"` 确保任何未声明字段都会触发校验错误，防止协议漂移。

```python
# central-agent/app/models.py 核心契约定义
class EdgeReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 禁止额外字段

    edge_id: str = Field(..., min_length=1, max_length=128)
    report_id: str | None = Field(default=None, max_length=128)
    source: str = Field(default="edge-agent", max_length=128)
    reported_at: datetime | None = None
    intel: EdgeReportPayload = Field(default_factory=EdgeReportPayload)

    @field_validator("edge_id", "source")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be empty.")
        return value
```

契约测试通过构造合法 payload 并验证 Pydantic 模型解析来确保边缘侧映射逻辑的正确性。测试用例 `test_edge_report_mapper_output_validates_against_central_contract` 验证了从边缘原始结果到中心持久化记录的完整转换链路。

Sources: [central-agent/app/models.py](central-agent/app/models.py#L92-L122), [central-agent/tests/test_contract_governance.py](central-agent/tests/test_contract_governance.py#L78-L103)

### EventPackageIn 契约与证据回拉机制

EventPackageIn 是事件级别情报的契约，区别于 EdgeReportIn 的批量上报模式，它承载单个威胁事件的深度上下文，包括 `identity`（事件标识）、`flow_summary`（流摘要）、`edge_assessment`（边缘研判结论）、`lightweight_evidence`（轻量证据）、`local_context`（本地上下文）和 `retrieval_handle`（证据回拉句柄）。

`retrieval_handle` 是端云协作的核心设计，它允许中心在需要完整证据时通过句柄从边缘节点拉取详细数据，避免了全量 pcap 上传的带宽浪费。契约测试验证了 `available_levels` 字段的合法性，确保中心只请求边缘实际缓存的证据级别。

```python
# edge-agent/app/report_mapper.py 证据句柄构造
def build_event_package(
    result: dict[str, Any],
    *,
    edge_id: str,
    event_id: str,
    flow_id: str,
    session_id: str,
    evidence_id: str,
    available_levels: list[str],  # 如 ["summary_plus", "full_packets"]
) -> dict[str, Any]:
    return {
        "edge_id": edge_id,
        "event_id": event_id,
        # ... 其他字段
        "event": {
            "identity": {...},
            "retrieval_handle": {
                "evidence_id": evidence_id,
                "available_levels": available_levels,
            },
        },
    }
```

Sources: [edge-agent/app/report_mapper.py](edge-agent/app/report_mapper.py#L157-L228), [central-agent/tests/test_contract_governance.py](central-agent/tests/test_contract_governance.py#L105-L200)

### 安全字段黑名单契约

`DENIED_INTEL_FIELDS` 定义了绝对禁止上传的字段名列表，包括 `pcap`、`payload`、`rawpackets` 等原始流量数据字段。黑名单通过 `normalize_field_name` 进行模糊匹配，拦截大小写、下划线、横线等变体形式，确保任何伪装的原始流量数据都无法通过契约验证。

契约测试 `test_forbidden_payload_like_fields_are_rejected_by_central_contract` 和 `test_event_package_rejects_forbidden_payload_like_fields` 验证了黑名单机制在 EdgeReportIn 和 EventPackageIn 两类契约中的强制执行。当边缘试图上传包含 `payload_hex: "deadbeef"` 的字段时，Pydantic 校验会抛出 `ValueError`，明确指出 `Field root.xxx is not allowed. Raw pcap or payload-like fields must not be uploaded.`。

```python
# central-agent/app/security.py 黑名单与递归校验
DENIED_INTEL_FIELDS = {
    "pcap", "pcapbase64", "rawpcap", "payload", "payloadhex",
    "rawpayload", "packethex", "fulll7content", ...
}

def validate_structured_intel(value: Any, path: str = "root") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = normalize_field_name(str(key))
            if normalized in DENIED_INTEL_FIELDS:
                raise ValueError(
                    f"Field `{path}.{key}` is not allowed. "
                    f"Raw pcap or payload-like fields must not be uploaded."
                )
            validate_structured_intel(nested, f"{path}.{key}")
```

Sources: [central-agent/app/security.py](central-agent/app/security.py#L6-L54), [central-agent/tests/test_contract_governance.py](central-agent/tests/test_contract_governance.py#L105-L145)

## HTTP 通信契约与故障隔离

HTTP 通信契约定义了边缘智能体向中心上报数据时的状态码语义、响应体结构和故障降级策略。边缘侧通过 `CentralReporter` 异步客户端实现超时控制、重试抑制和状态转换，确保网络故障时边缘业务不受阻塞。

### 状态码语义与响应契约

中心智能体对边缘上报的响应严格遵循 REST 语义：`201 Created` 表示数据成功入库并返回存储元数据，`409 Conflict` 表示重复上报（主键冲突），`400 Bad Request` 表示契约校验失败，`500 Internal Server Error` 表示存储异常。边缘侧根据状态码执行不同策略：201 记录成功状态，409 记录冲突并跳过，非 2xx 状态统一转为 `failed` 状态但不影响本地检测流水线。

```python
# edge-agent/app/central_reporter.py 状态码处理
async def report(self, payload: dict[str, Any]) -> dict[str, Any]:
    if not self.base_url:
        return {"status": "disabled", "message": "CENTRAL_AGENT_URL is empty"}
    
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        body = response.json()
        return {
            "status": body.get("status", "stored"),
            "report_id": body.get("report_id"),
            "received_at": body.get("received_at"),
        }
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            return {"status": "conflict", "error_code": "REPORT_ID_CONFLICT"}
        return {"status": "failed", "error_code": "CENTRAL_REPORT_UPLOAD_FAILED"}
    except Exception as exc:
        return {"status": "failed", "error_code": "CENTRAL_REPORT_UPLOAD_FAILED"}
```

契约测试通过 Mock `httpx.AsyncClient.post` 的返回值验证边缘侧对各类响应的正确处理。测试用例覆盖了 201 成功、409 冲突、500 服务器错误、网络异常等场景，确保边缘在任何情况下都不会因上报失败而中断本地检测流程。

Sources: [edge-agent/app/central_reporter.py](edge-agent/app/central_reporter.py#L18-L69), [edge-agent/tests/test_central_reporter.py](edge-agent/tests/test_central_reporter.py#L16-L198)

### 故障隔离与降级策略

边缘智能体在中心不可达时通过 `disabled` 状态优雅降级，此时检测结果仅在本地缓存，通过 `evidence_cache` 保留证据句柄，待网络恢复后异步上报。测试用例 `test_report_returns_disabled_when_base_url_missing` 验证了 `CENTRAL_AGENT_URL` 未配置时的安全降级行为。

端到端集成测试 `test_failed_central_reporting_is_recorded_without_failing_pipeline` 验证了上报失败不影响检测流水线完成：即使 `central_reporter.report_event` 返回 `{"status": "failed"}`，边缘任务状态仍标记为 `COMPLETED`，并在 `result["meta"]["central_reporting"]` 中记录失败详情，便于后续运维排查。

Sources: [edge-agent/tests/test_central_reporter.py](edge-agent/tests/test_central_reporter.py#L16-L30), [edge-agent/tests/test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L89-L154)

## 契约测试覆盖维度

契约测试从四个维度验证端云协作的一致性，确保架构演进中任何破坏性变更都会被测试拦截。测试代码通过跨模块导入验证边缘映射逻辑与中心校验逻辑的对称性。

| 测试维度 | 验证目标 | 测试文件 | 关键用例 |
|---------|---------|---------|---------|
| 数据格式契约 | EdgeReportIn/EventPackageIn 结构合法性 | `test_contract_governance.py` | `test_edge_report_mapper_output_validates_against_central_contract` |
| 安全约束契约 | DENIED_INTEL_FIELDS 黑名单强制执行 | `test_contract_governance.py` | `test_forbidden_payload_like_fields_are_rejected_by_central_contract` |
| HTTP 通信契约 | 状态码语义、响应体结构、故障降级 | `test_central_reporter.py` | `test_report_returns_stored_on_201`, `test_report_returns_conflict_on_409` |
| 基础设施契约 | Docker 构建上下文、环境变量一致性 | `test_container_slimming_contracts.py` | `test_compose_uses_central_edge_model_service_for_edge_classification` |
| 端到端集成契约 | 上报失败不影响检测流水线 | `test_pipeline_reporting.py` | `test_failed_central_reporting_is_recorded_without_failing_pipeline` |

基础设施契约测试验证了 Docker Compose 中各服务的环境变量一致性，例如 `CLASSIFICATION_MODEL_BASE_URL` 在 `edge-agent`、`edge-agent-edge2`、`edge-agent-edge3` 三个边缘节点中必须指向同一个中心模型服务 `http://central-edge-model-service:8090`，确保多边缘节点部署时的配置一致性。

Sources: [central-agent/tests/test_contract_governance.py](central-agent/tests/test_contract_governance.py#L1-L342), [edge-agent/tests/test_central_reporter.py](edge-agent/tests/test_central_reporter.py#L1-L198), [tests/test_container_slimming_contracts.py](tests/test_container_slimming_contracts.py#L1-L250)

## 契约演进与向后兼容性

契约演进通过测试断言确保文档与实现的一致性。测试用例 `test_architecture_doc_describes_event_package_and_dual_loops` 验证了架构文档中 `event package`、`retrieval handle`、`ingest`、`triage` 等关键术语的存在，确保文档更新与代码实现同步。

测试还验证了 API 规范文档与运行时代码的双向一致性：`test_docs_only_claim_action_dispatch_when_runtime_supports_it` 检查架构文档中声称的动作下发机制是否在 `edge_client.py` 和 `review_loop.py` 中有对应实现。这种文档-代码-测试三位一体的验证机制，确保了契约演进中的向后兼容性。

Sources: [central-agent/tests/test_contract_governance.py](central-agent/tests/test_contract_governance.py#L193-L342), [docs/references/api_specs.md](docs/references/api_specs.md)

## 契约测试执行建议

契约测试应在以下场景触发执行：

1. **边缘智能体代码变更**：修改 `report_mapper.py`、`central_reporter.py` 或 Pydantic 模型时
2. **中心智能体接口变更**：修改 `/api/v1/reports` 或 `/api/v1/events` 接口时
3. **部署配置变更**：修改 Docker Compose 环境变量或服务依赖关系时
4. **架构文档更新**：修改 API 规范或架构设计文档后，运行文档-代码一致性断言

执行命令示例：
```bash
# 数据格式契约测试
python3 -m unittest central-agent.tests.test_contract_governance

# HTTP 通信契约测试
python3 -m unittest edge-agent.tests.test_central_reporter

# 端到端集成契约测试
python3 -m unittest edge-agent.tests.test_pipeline_reporting

# 基础设施契约测试
python3 -m unittest tests.test_container_slimming_contracts
```

契约测试是端云协作架构的稳定性基石，建议在 CI/CD 流水线中作为强制检查项，确保任何破坏性变更都在合并前被发现。测试覆盖了数据格式、安全约束、通信协议和基础设施四个维度，为多边缘节点协同部署提供了可靠的契约保障。