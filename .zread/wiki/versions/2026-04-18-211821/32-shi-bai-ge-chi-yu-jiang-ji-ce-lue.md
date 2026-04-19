探微系统采用**分层隔离、优雅降级**的设计原则，确保边缘检测闭环的稳定性与端云协作的可靠性。本文档详细阐述各层级服务的超时配置、错误处理机制、降级策略及其实现细节，帮助开发者理解系统在异常场景下的行为边界与恢复路径。

Sources: [architecture.md](docs/design-docs/architecture.md#L1-L200)

## 超时配置与错误码体系

### 服务超时分层设计

系统采用**差异化超时配置**策略，依据服务层级与响应时效要求设定合理的超时阈值，避免上游服务阻塞下游检测闭环：

```mermaid
flowchart TD
    A[流量输入] --> B[Edge Agent<br/>检测主链]
    B --> C[SVM 服务<br/>5秒超时]
    B --> D[分类模型服务<br/>30秒超时]
    B --> E[Central Agent 上报<br/>5秒超时<br/>降级不阻断]
    F[Central Agent<br/>研判主链] --> G[External LLM<br/>45秒超时]
    F --> H[Edge 回拉<br/>10秒超时]
    
    style C fill:#ff6b6b
    style D fill:#ffa502
    style E fill:#7bed9f
    style G fill:#ff6b6b
```

**超时配置详解**：

| 服务层级 | 环境变量 | 默认值 | 设计依据 |
|---------|---------|--------|---------|
| SVM 初筛 | `SVM_SERVICE_URL` 内嵌 | 5 秒 | 微秒级响应特性，过长超时会阻塞流重组阶段 |
| Edge 分类模型 | `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` | 30 秒 | LLM推理需留足计算时间，但需防止无限等待 |
| Central 上报 | `CENTRAL_AGENT_TIMEOUT_SECONDS` | 5 秒 | 非关键路径，快速失败以避免拖慢本地闭环 |
| External LLM | `EXTERNAL_LLM_TIMEOUT_SECONDS` | 45 秒 | 中心研判允许更长等待，但需合理上限 |
| Edge 回拉 | `EDGE_CLIENT_TIMEOUT_SECONDS` | 10 秒 | Context retrieval 需在合理时间内响应 |

Sources: [main.py](edge-agent/app/main.py#L69-L71), [classification_model_client.py](edge-agent/app/classification_model_client.py#L27-L29), [llm_client.py](central-agent/app/llm_client.py#L20-L22), [edge_client.py](central-agent/app/edge_client.py#L24-L26)

### 结构化错误码体系

系统定义统一的错误码命名规范，确保错误信息在端云协作链路中可追溯、可诊断：

```mermaid
mindmap
  root((Error Code<br/>Taxonomy))
    Edge Layer
      SVM_SERVICE_UNAVAILABLE
        Timeout
        HTTP Error
        Network Failure
      MODEL_SERVICE_UNAVAILABLE
        Timeout
        Invalid Response Format
        Parse Failure
      CENTRAL_REPORT_UPLOAD_FAILED
      CENTRAL_EVENT_UPLOAD_FAILED
    Central Layer
      EXTERNAL_LLM_NOT_CONFIGURED
      EXTERNAL_LLM_UNAVAILABLE
      EXTERNAL_LLM_INVALID_RESPONSE
      EDGE_CONTEXT_FETCH_FAILED
      EDGE_ACTION_FAILED
      CASE_NOT_FOUND
    Shared
      REPORT_ID_CONFLICT
      EVENT_ID_CONFLICT
```

每个错误码携带结构化的 `detail` 对象，包含 `error_code` 与 `message` 字段，便于控制台展示与日志审计：

```json
{
  "detail": {
    "error_code": "MODEL_SERVICE_UNAVAILABLE",
    "message": "Model service timeout"
  }
}
```

Sources: [classification_model_client.py](edge-agent/app/classification_model_client.py#L8-L12), [main.py](edge-agent/app/main.py#L254-L263), [edge_client.py](central-agent/app/edge_client.py#L81-L90), [llm_client.py](central-agent/app/llm_client.py#L53-L70)

## 分层降级策略

### L1: 服务调用降级

**核心原则**：服务调用失败时返回结构化状态而非抛出异常，确保下游逻辑可继续处理。

#### Edge Agent 上报降级

`CentralReporter` 采用**优雅失败模式**，当 `CENTRAL_AGENT_URL` 为空时返回 `disabled` 状态并跳过上报；当网络或 HTTP 错误时返回 `failed` 状态，均不抛出异常：

```python
async def report_event(self, payload: dict[str, Any]) -> dict[str, Any]:
    if not self.base_url:
        return {
            "status": "disabled",
            "message": "CENTRAL_AGENT_URL is empty; skipping upload.",
        }
    
    # HTTP 错误捕获，返回 failed 状态
    except httpx.HTTPStatusError as exc:
        return {
            "status": "failed",
            "error_code": "CENTRAL_EVENT_UPLOAD_FAILED",
            "message": message,
        }
```

Edge Agent 在 `attach_central_reporting` 中捕获所有异常，将失败状态写入 `task.result.meta.central_reporting`，但**不阻断检测主链**：

```python
try:
    status = await central_reporter.report_event(event_package)
except Exception as exc:
    status = {
        "status": "failed",
        "error_code": "CENTRAL_EVENT_UPLOAD_FAILED",
        "message": str(exc),
    }
```

Sources: [central_reporter.py](edge-agent/app/central_reporter.py#L14-L21), [central_reporter.py](edge-agent/app/central_reporter.py#L62-L72), [main.py](edge-agent/app/main.py#L306-L314)

### L2: LLM 响应处理降级

**核心原则**：LLM 返回非结构化响应时，自动包装为可处理的结构，避免下游解析崩溃。

#### Classification Contract 解析降级

当 LLM 返回非 JSON、非法标签或缺失字段时，`parse_classification_response` 自动降级为 `Suspicious` 标签并设置 `parse_status` 标记失败原因：

```mermaid
flowchart LR
    A[LLM Raw Response] --> B{JSON Parse?}
    B -->|Success| C{Valid Label?}
    B -->|Failure| D[parse_failed<br/>label=Suspicious<br/>guardrail_candidate=True]
    C -->|Valid| E[ok<br/>Original Label]
    C -->|Invalid| F[invalid_label<br/>label=Suspicious<br/>guardrail_candidate=True]
    
    style D fill:#ffa502
    style F fill:#ffa502
```

解析结果包含关键元数据供下游决策：

| 字段 | 含义 | 降级行为 |
|------|------|---------|
| `label` | 最终标签 | 失败时强制为 `Suspicious` |
| `parse_status` | 解析状态 | `ok`, `parse_failed`, `invalid_label` |
| `guardrail_candidate` | 是否需守卫审查 | 失败或 Normal 时为 `True` |
| `raw_response` | 原始输出截断 | 最多保留 300 字符供诊断 |

Sources: [classification_contract.py](edge-agent/app/classification_contract.py#L38-L57), [classification_contract.py](edge-agent/app/classification_contract.py#L97-L125)

#### Central LLM 响应降级

Central Agent 的 `ExternalLLMClient` 对非 JSON 响应进行智能包装：

```python
def _parse_content(self, content: str) -> dict[str, Any]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        # 非 JSON 时包装为结构化响应
        parsed = {
            "summary": content,
            "findings": [],
            "recommended_actions": [],
            "confidence_notes": "The external model did not return valid JSON",
        }
```

Sources: [llm_client.py](central-agent/app/llm_client.py#L122-L134)

### L3: 守卫纠偏降级

**核心原则**：当 LLM 判断为 Normal 但多维度信号强烈矛盾时，强制纠正为 Suspicious。

#### Guardrail 规则引擎

`apply_guardrails` 实现保守纠偏策略，仅当**多个高置信度信号叠加**时才覆盖 LLM 的 Normal 判断：

```mermaid
flowchart TD
    A[LLM: Normal<br/>Confidence < 0.8] --> B{SVM Confidence?}
    B -->|≥ 0.9| C[Rule 4: 强覆盖<br/>Suspicious]
    B -->|< 0.9| D{SMB Pattern?}
    D -->|Port 445 + ≥3 packets| E[Rule 1: SMB Exploit<br/>Suspicious]
    D -->|否| F{Scan Signals?}
    F -->|存在 + SVM ≥ 0.7| G[Rule 3: Port Scan<br/>Suspicious]
    F -->|否| H[保留 LLM Normal]
    
    style C fill:#ff6b6b
    style E fill:#ff6b6b
    style G fill:#ff6b6b
```

**触发条件矩阵**：

| 规则 | 触发条件 | 输出 |
|------|---------|------|
| Rule 1 | `dst_port=445` + `packet_count≥3` + SVM≥0.7 + LLM低置信度 | `overruled_by_guardrail: smb_exploit_pattern` |
| Rule 3 | Evidence 含 scan 信号 + SVM≥0.7 + LLM Normal | `overruled_by_guardrail: port_scan_pattern` |
| Rule 4 | SVM≥0.9 + LLM Normal + LLM 置信度缺失或<0.8 | `overruled_by_guardrail: svm_llm_conflict` |

Guardrail 输出包含 `guardrail_adjusted` 标记，便于追溯纠偏决策：

```python
result["final_label"] = "Suspicious"
result["guardrail_adjusted"] = True
result["final_reason"] = "overruled_by_guardrail: svm_llm_conflict"
```

Sources: [classification_guardrails.py](edge-agent/app/classification_guardrails.py#L1-L98)

## 服务健康检查与隔离机制

### Docker Compose 健康检查配置

系统通过 Docker Compose 的健康检查机制实现服务依赖隔离，确保上游服务就绪后才启动下游：

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8002/health"]
  interval: 30s      # 检查间隔
  timeout: 10s       # 单次检查超时
  start_period: 15s  # 启动等待期
  retries: 3         # 重试次数

depends_on:
  central-edge-model-service:
    condition: service_healthy  # 依赖健康状态而非简单启动
  svm-filter-service:
    condition: service_healthy
```

**健康检查策略对比**：

| 服务 | 检查方法 | 启动等待期 | 设计依据 |
|------|---------|----------|---------|
| SVM Filter | `curl /health` | 10s | 轻量服务，快速就绪 |
| Edge Agent | `curl /health` | 15s | 需等待依赖服务 |
| Central Edge Model | Python HTTP + upstream_ready 检查 | 180s | vLLM 模型加载耗时 |
| Central Agent | `curl /health` | N/A | 无 GPU 依赖 |

Sources: [docker-compose.yml](docker-compose.yml#L41-L43), [docker-compose.yml](docker-compose.yml#L114-L127), [docker-compose.yml](docker-compose.yml#L126-L128)

### Edge Agent 独立闭环能力

Edge Agent 设计为**本地检测闭环可独立运行**，即使 Central Agent 完全不可用，仍能完成核心检测任务：

```mermaid
flowchart TD
    A[流量输入] --> B[流重组]
    B --> C[SVM 初筛]
    C --> D[LLM 分类]
    D --> E[结果封装]
    E --> F{Central Agent<br/>可用?}
    F -->|可用| G[上报 Event Package]
    F -->|不可用| H[本地完成<br/>记录 failed 状态]
    G --> I[返回结果]
    H --> I
    
    style H fill:#7bed9f
```

关键设计：
- `CENTRAL_AGENT_URL` 可配置为空，系统自动跳过上报
- 上报失败写入 `meta.central_reporting` 元数据，不影响主检测结果
- Evidence Cache 本地缓存 15 分钟，支持短期回拉需求

Sources: [main.py](edge-agent/app/main.py#L69-L70), [main.py](edge-agent/app/main.py#L288-L315), [evidence_cache.py](edge-agent/app/evidence_cache.py#L12-L18)

### Evidence Cache 本地隔离

证据缓存采用**内存隔离 + TTL 自动清理**机制，避免长期占用资源：

```python
class EvidenceCache:
    def __init__(self, default_ttl_seconds: int = 900):
        self.default_ttl_seconds = max(int(default_ttl_seconds), 1)
        self._items: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = Lock()  # 多线程安全
    
    def get(self, event_id: str, evidence_id: str, *, level: str):
        # 过期自动清理
        if item["expires_at"] <= self._time_source():
            del self._items[key]
            raise KeyError(key)
```

**证据访问级别分层**：

| 级别 | 包含内容 | 用途 |
|------|---------|------|
| `summary_plus` | Summary + Threat count + Edge label | 快速概览 |
| `evidence_plus` | Summary + Evidence + Statistics | 标准取证 |
| `correlated_flows` | Evidence + Correlated flows | 关联分析 |
| `raw_window` | 全量 + Raw window snippet | 深度诊断 |

Sources: [evidence_cache.py](edge-agent/app/evidence_cache.py#L1-L81), [central_reporter.py](edge-agent/app/central_reporter.py#L14-L21)

## 异常路径行为矩阵

### Edge Agent 异常处理全景

| 异常场景 | 行为 | 对主链影响 | 错误码 |
|---------|------|----------|--------|
| SVM 服务超时 | 抛出 HTTPException 503 | **阻断检测** | `SVM_SERVICE_UNAVAILABLE` |
| SVM 服务 HTTP 错误 | 抛出 HTTPException 503 | **阻断检测** | `SVM_SERVICE_UNAVAILABLE` |
| 模型服务超时 | 抛出 HTTPException 503 | **阻断推理** | `MODEL_SERVICE_UNAVAILABLE` |
| 模型响应格式错误 | 抛出 HTTPException 503 | **阻断推理** | `MODEL_SERVICE_UNAVAILABLE` |
| Central URL 为空 | 返回 disabled 状态 | **不影响主链** | N/A |
| Central 上报超时 | 返回 failed 状态 | **不影响主链** | `CENTRAL_EVENT_UPLOAD_FAILED` |
| Central HTTP 500 | 返回 failed 状态 | **不影响主链** | `CENTRAL_EVENT_UPLOAD_FAILED` |
| LLM 返回非 JSON | 降级为 Suspicious | **不影响主链** | `parse_failed` |
| LLM 返回非法标签 | 降级为 Suspicious | **不影响主链** | `invalid_label` |
| Evidence Cache 过期 | 抛出 KeyError | **不影响主链** | N/A |

Sources: [main.py](edge-agent/app/main.py#L254-L263), [main.py](edge-agent/app/main.py#L561-L568), [classification_contract.py](edge-agent/app/classification_contract.py#L97-L125)

### Central Agent 异常处理全景

| 异常场景 | 行为 | 对研判影响 | 错误码 |
|---------|------|----------|--------|
| External LLM 未配置 | 抛出 HTTPException 503 | **阻断研判** | `EXTERNAL_LLM_NOT_CONFIGURED` |
| External LLM 超时 | 抛出 HTTPException 503 | **阻断研判** | `EXTERNAL_LLM_UNAVAILABLE` |
| External LLM HTTP 错误 | 抛出 HTTPException 503 | **阻断研判** | `EXTERNAL_LLM_UNAVAILABLE` |
| External LLM 返回非 JSON | 包装为结构化响应 | **不影响研判** | N/A |
| Edge 回拉超时 | 抛出 HTTPException 503 | **阻断取证** | `EDGE_CONTEXT_FETCH_FAILED` |
| Edge 回拉无效响应 | 抛出 HTTPException 503 | **阻断取证** | `EDGE_CONTEXT_INVALID_RESPONSE` |
| Case 不存在 | 抛出 HTTPException 404 | **阻断查询** | `CASE_NOT_FOUND` |
| Report ID 冲突 | 抛出 HTTPException 409 | **阻断写入** | `REPORT_ID_CONFLICT` |

Sources: [llm_client.py](central-agent/app/llm_client.py#L37-L70), [edge_client.py](central-agent/app/edge_client.py#L41-L60), [review_loop.py](central-agent/app/review_loop.py#L30-L42)

## 降级测试覆盖策略

### 核心降级路径验证

系统通过自动化测试验证关键降级路径的正确性：

```mermaid
flowchart LR
    A[Test Suite] --> B[Central Reporter]
    B --> C[test_report_returns_disabled<br/>验证空 URL 跳过]
    B --> D[test_report_returns_failed<br/>验证 HTTP 错误不抛异常]
    A --> E[Pipeline Reporting]
    E --> F[test_failed_central_reporting<br/>验证上报失败不阻断检测]
    E --> G[test_pipeline_marks_task_failed<br/>验证 SVM 失败记录状态]
    A --> H[Classification Contract]
    H --> I[test_parse_failed<br/>验证非 JSON 降级]
    H --> J[test_invalid_label<br/>验证非法标签降级]
```

**关键测试断言示例**：

```python
# 测试上报失败不阻断主链
async def test_failed_central_reporting_is_recorded_without_failing_pipeline():
    # ... mock central_reporter.report_event 返回 failed ...
    await main.run_detection_pipeline(task.task_id)
    
    # 主链仍完成
    self.assertEqual(task.status, main.TaskStage.COMPLETED)
    # 失败状态正确记录
    self.assertEqual(task.result["meta"]["central_reporting"]["status"], "failed")
```

Sources: [test_central_reporter.py](edge-agent/tests/test_central_reporter.py#L15-L22), [test_pipeline_reporting.py](edge-agent/tests/test_pipeline_reporting.py#L88-L109), [test_classification_contract.py](edge-agent/tests/test_classification_contract.py#L1-L161)

## 部署模式与降级能力

### 模式 A: 边缘闭环（不含 Central）

适用于仅验证边缘检测链路，Central Agent 相关功能视为降级：

```bash
docker compose up -d central-edge-model-service svm-filter-service edge-agent console
```

此模式下：
- Console 的中央分析、cases、corrections 入口降级不可用
- Edge Agent 本地检测闭环正常完成
- `CENTRAL_AGENT_URL` 可留空或容忍上报失败

Sources: [deployment.md](docs/references/deployment.md#L118-L133)

### 模式 B: 完整三层（默认模式）

包含 Central Agent，但需配置 External LLM：

```bash
export EXTERNAL_LLM_BASE_URL="https://your-llm-endpoint.example/v1"
export EXTERNAL_LLM_API_KEY="your-api-key"
export EDGE_CONTEXT_URL_MAP='{"edge1":"http://edge-agent:8002"}'
docker compose up -d
```

若 External LLM 未配置，Central Agent 健康检查仍通过但研判功能返回 503。

Sources: [deployment.md](docs/references/deployment.md#L135-L153)

## 运维最佳实践

### 失败诊断流程

当服务出现异常时，按以下流程诊断：

```mermaid
flowchart TD
    A[异常现象] --> B{服务层级?}
    B -->|Edge Layer| C[检查 SVM/Model Health]
    B -->|Central Layer| D[检查 External LLM Config]
    C --> E[查看 error_code 字段]
    D --> E
    E --> F[检索对应环境变量]
    F --> G[调整超时或 URL 配置]
    G --> H[重启服务验证]
    
    style E fill:#ffa502
```

**关键诊断命令**：

```bash
# 健康检查
curl -s http://localhost:8002/health
curl -s http://localhost:8090/health

# 错误码查询（grep 日志）
docker logs tanwei-edge-agent | grep "error_code"

# 超时配置验证
docker exec tanwei-edge-agent env | grep TIMEOUT
```

### 降级配置优化建议

| 场景 | 建议配置 | 理由 |
|------|---------|------|
| 高延迟网络 | 增加 `CLASSIFICATION_REQUEST_TIMEOUT_SECONDS` 至 60s | LLM 推理可能耗时 |
| Central 不部署 | 设置 `CENTRAL_AGENT_URL=""` | 避免无效等待，快速降级 |
| Edge 多实例 | 补齐 `EDGE_CONTEXT_URL_MAP` | 支持按 edge_id 回拉 |
| GPU 资源受限 | 减少 `VLLM_GPU_MEMORY_UTILIZATION` 至 0.6 | 防止模型服务崩溃 |

Sources: [deployment.md](docs/references/deployment.md#L53-L91), [docker-compose.yml](docker-compose.yml#L9-L12)

## 下一步阅读建议

理解失败隔离与降级策略后，建议继续阅读以下文档：

- **[数据持久化与备份策略](33-shu-ju-chi-jiu-hua-yu-bei-fen-ce-lue)** - 了解 Evidence Cache 与 Central DB 的持久化机制
- **[延迟与带宽压降目标](34-yan-chi-yu-dai-kuan-ya-jiang-mu-biao)** - 理解超时配置的性能边界约束
- **[端云协作契约测试](38-duan-yun-xie-zuo-qi-yue-ce-shi)** - 查看降级路径的自动化测试覆盖