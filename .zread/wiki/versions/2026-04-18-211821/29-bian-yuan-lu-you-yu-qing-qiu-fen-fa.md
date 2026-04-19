Console 后端作为项目统一控制入口，承担着检测请求的路由与分发职责。本文档阐述后端如何根据用户选择的边缘节点（Edge）将检测任务精准投递到目标服务，以及广播模式下的多节点并行分发机制。核心设计原则是"默认单 Edge 定向，广播需显式启用"，确保多边缘节点场景下的语义清晰可控。

Sources: [main.py](console/backend/app/main.py#L1-L200), [edge_routing.py](console/backend/app/edge_routing.py#L1-L43)

## 架构定位与职责边界

Console 后端在整个系统中扮演"请求代理与状态管理"角色，不直接执行流量检测，而是将用户请求路由到对应的 Edge Agent。这种架构设计保证了边缘检测闭环的独立性——每个 Edge Agent 可以独立完成从流量提取、SVM 初筛到 LLM 推理的完整流水线，Console 仅负责任务编排与结果聚合。

```mermaid
graph TB
    subgraph Console["Console Backend"]
        API["FastAPI Endpoints"]
        Router["Edge Router"]
        State["Task State Manager"]
        Client["Central Agent Client"]
    end
    
    subgraph Edges["Edge Agents"]
        Edge1["edge1<br/>:8002"]
        Edge2["edge2<br/>:8002"]
        Edge3["edge3<br/>:8002"]
    end
    
    subgraph Central["Central Agent"]
        CA["Central API<br/>:8003"]
    end
    
    User["用户请求"] --> API
    API --> Router
    Router --> Edge1
    Router -.广播模式.-> Edge2
    Router -.广播模式.-> Edge3
    Edge1 -->|检测结果| State
    Edge2 -->|检测结果| State
    Edge3 -->|检测结果| State
    Client --> CA
    CA -->|全网研判| Client
    
    style Router fill:#e1f5fe
    style State fill:#fff3e0
```

请求路由流程分为两个阶段：第一阶段是环境配置解析，系统启动时从环境变量构建 Edge ID 到 URL 的映射表；第二阶段是运行时路由决策，根据请求参数确定目标 Edge 列表并执行投递。

Sources: [main.py](console/backend/app/main.py#L67-L92), [architecture.md](docs/design-docs/architecture.md#L1-L50)

## Edge URL 映射构建机制

系统启动时通过 `_build_edge_url_map()` 函数构建边缘节点地址映射表，该函数按照优先级顺序解析配置源：首先使用环境变量 `EDGE_URL_MAP` 中的显式配置，格式为逗号分隔的 `edge_id=url` 对；其次回退到 `EDGE_AGENT_URL` 环境变量作为 `edge1` 的默认值；最后为常见的多边缘部署场景提供默认值（`edge2` 和 `edge3` 分别指向对应的 Docker 服务名）。

```python
def _build_edge_url_map() -> Dict[str, str]:
    """Build edge_id -> URL mapping from environment or defaults."""
    url_map: Dict[str, str] = {
        "edge1": os.getenv("EDGE_AGENT_URL", "http://edge-agent:8002"),
    }
    if EDGE_URL_MAP_STR:
        for entry in EDGE_URL_MAP_STR.split(","):
            entry = entry.strip()
            if "=" not in entry:
                continue
            edge_id, url = entry.split("=", 1)
            url_map[edge_id.strip()] = url.strip()
    # Common defaults for multi-edge profiles
    if "edge2" not in url_map:
        url_map["edge2"] = "http://edge-agent-edge2:8002"
    if "edge3" not in url_map:
        url_map["edge3"] = "http://edge-agent-edge3:8002"
    return url_map
```

这种分层配置策略确保了开发环境（使用默认 Docker 服务名）、演示环境（单 Edge 部署）、生产环境（多 Edge 显式配置）的平滑过渡。环境变量配置示例见下表：

| 环境变量 | 示例值 | 说明 |
|---------|--------|------|
| `EDGE_AGENT_URL` | `http://edge-agent:8002` | 单 Edge 部署时的默认地址 |
| `EDGE_URL_MAP` | `edge1=http://192.168.1.10:8002,edge2=http://192.168.1.11:8002` | 多 Edge 显式映射 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | Central Agent 地址 |

Sources: [main.py](console/backend/app/main.py#L67-L92), [deployment.md](docs/references/deployment.md#L44-L100)

## 路由解析策略

路由解析核心逻辑封装在 `edge_routing.py` 模块的 `resolve_edge_targets()` 函数中，该函数接收四个参数：`selected_edge_id`（用户选定的主 Edge ID）、`broadcast_enabled`（广播模式开关）、`broadcast_edge_ids`（广播目标列表）、`edge_url_map`（地址映射表）。函数返回 `(edge_id, url)` 元组列表，每个元组代表一个需要投递的目标。

**路由决策遵循以下优先级**：

1. **广播模式优先**：如果 `broadcast_enabled=True` 且 `broadcast_edge_ids` 非空，则返回列表中所有有效 Edge（跳过映射表中不存在的 ID）
2. **单 Edge 定向**：否则返回包含 `selected_edge_id` 的单元素列表，若该 ID 不在映射表中则抛出 `ValueError`

```python
def resolve_edge_targets(
    *,
    selected_edge_id: str,
    broadcast_enabled: bool,
    broadcast_edge_ids: List[str],
    edge_url_map: Dict[str, str],
) -> List[Tuple[str, str]]:
    """Resolve target edge agents for a detection request."""
    if broadcast_enabled and broadcast_edge_ids:
        return [
            (edge_id, edge_url_map[edge_id])
            for edge_id in broadcast_edge_ids
            if edge_id in edge_url_map
        ]

    if selected_edge_id not in edge_url_map:
        raise ValueError(f"Unknown edge_id: {selected_edge_id}")

    return [(selected_edge_id, edge_url_map[selected_edge_id])]
```

这种设计确保了**显式意图原则**：普通检测永远不会意外扩散到多个节点，只有明确启用广播模式才会触发多目标投递。测试用例验证了各种边界条件，包括空广播列表回退、未知 Edge ID 拒绝、广播列表中无效 ID 过滤等场景。

Sources: [edge_routing.py](console/backend/app/edge_routing.py#L9-L43), [test_demo_samples.py](console/backend/tests/test_demo_samples.py#L20-L80)

## 检测请求分发模式

Console 后端提供两种检测入口：文件上传检测（`/api/detect`）和演示样本检测（`/api/detect-demo`）。前者是简化接口，固定投递到 `edge1`；后者支持完整的 Edge 选择和广播语义，是本文档的重点分析对象。

### 单 Edge 定向检测

演示样本检测接口接收 `DemoDetectRequest` 请求体，包含 `sample_id`（样本文件名）、`edge_id`（目标 Edge）、`broadcast_enabled`（广播开关）、`broadcast_edge_ids`（广播列表）四个字段。当 `broadcast_enabled=False` 时，路由解析函数返回单元素列表，后台任务启动 `process_detection()` 协程，该协程执行以下流程：

1. **文件准备**：从演示样本目录复制文件到上传目录，文件名格式为 `{task_id}_{original_filename}`
2. **任务初始化**：在全局 `tasks` 字典中创建任务记录，初始状态为 `pending`，进度为 0
3. **Edge 调用**：通过 HTTP POST 向 Edge Agent 的 `/api/detect` 端点发送 multipart/form-data 请求，包含 PCAP 文件内容
4. **状态轮询**：每秒查询 Edge Agent 的 `/api/status/{task_id}` 端点，映射阶段名称并更新任务进度
5. **结果拉取**：检测完成后从 `/api/result/{task_id}` 获取完整结果并存储到任务记录

```mermaid
sequenceDiagram
    participant User as 用户
    participant Console as Console Backend
    participant Router as Edge Router
    participant Edge as Edge Agent
    
    User->>Console: POST /api/detect-demo<br/>{sample_id, edge_id}
    Console->>Router: resolve_edge_targets(edge_id)
    Router-->>Console: [(edge_id, url)]
    Console->>Console: 创建任务 task_id
    Console->>Edge: POST /api/detect (pcap file)
    Edge-->>Console: {edge_task_id}
    loop 每秒轮询
        Console->>Edge: GET /api/status/{edge_task_id}
        Edge-->>Console: {stage, progress, message}
        Console->>Console: 更新 tasks[task_id]
    end
    Console->>Edge: GET /api/result/{edge_task_id}
    Edge-->>Console: 检测结果 JSON
    Console->>Console: 存储 tasks[task_id]["result"]
    User->>Console: GET /api/status/{task_id}
    Console-->>User: {status: completed, progress: 100}
    User->>Console: GET /api/result/{task_id}
    Console-->>User: 完整检测结果
```

阶段映射表将 Edge Agent 的内部阶段转换为用户友好的中文描述：

| Edge 阶段 | 显示阶段 | 进度 | 消息 |
|----------|---------|------|------|
| `pending` | `pending` | 0% | 等待处理 |
| `flow_reconstruction` | `flow_reconstruction` | 25% | 正在提取五元组、重组流 |
| `svm_filtering` | `svm_filtering` | 50% | SVM 初筛丢弃正常流量 |
| `llm_inference` | `llm_inference` | 75% | 大模型正在进行 Token 推理 |
| `completed` | `completed` | 100% | 检测完成 |
| `failed` | `failed` | 0% | 检测失败 |

Sources: [main.py](console/backend/app/main.py#L201-L400), [main.py](console/backend/app/main.py#L600-L720)

### 广播模式多节点并行检测

当 `broadcast_enabled=True` 且 `broadcast_edge_ids` 非空时，路由解析返回多个目标，后台任务启动 `process_detection_multi_edge()` 协程。该协程**顺序执行**每个 Edge 的检测（非并发，避免资源竞争），收集所有结果后进行聚合处理。

广播模式的结果处理遵循以下规则：

1. **主 Edge 优先**：`broadcast_edge_ids` 列表的第一个 Edge 被视为主 Edge，其检测结果优先作为任务结果
2. **部分失败容忍**：只要有至少一个 Edge 成功，任务状态即为 `completed`，失败信息存储在 `edge_failures` 字段
3. **全失败标记**：若所有 Edge 均失败，任务状态为 `failed`，错误信息聚合所有失败原因

```python
# 结果聚合逻辑
completed_results = {
    edge_id: payload["result"]
    for edge_id, payload in edge_results.items()
    if payload.get("status") == "completed" and "result" in payload
}
failed_results = {
    edge_id: payload.get("error", "Unknown error")
    for edge_id, payload in edge_results.items()
    if payload.get("status") != "completed"
}

if primary_edge_id in completed_results:
    tasks[task_id]["result"] = completed_results[primary_edge_id]
elif completed_results:
    tasks[task_id]["result"] = next(iter(completed_results.values()))
```

广播模式的设计初衷是支持"对比测试"和"压测验证"场景，允许用户将同一样本发送到多个边缘节点观察检测结果差异。UI 层需要明确标注这是"广播模式"而非普通检测，避免用户误解为单一节点操作。

Sources: [main.py](console/backend/app/main.py#L404-L450), [multi-edge-routing-design.md](docs/exec-plans/completed/superpowers-specs/2026-04-17-multi-edge-routing-design.md#L30-L75)

## 错误处理与降级策略

Console 后端对 Edge Agent 的调用实现了多层降级保护，确保上游服务不可用时仍能返回有意义的结果：

### 超时与重试策略

检测请求的超时设置分为两类：**文件上传请求**使用 300 秒超时（允许大文件传输），**状态查询请求**使用 10 秒超时（快速响应）。状态轮询的最大次数由环境变量 `EDGE_AGENT_POLL_MAX_ATTEMPTS` 控制，默认 600 次（即 10 分钟），超时后任务标记为失败，错误信息为 "Polling timeout: detection did not reach terminal state"。

### Mock 结果降级

当 Edge Agent 不可用时（HTTP 错误、网络超时等），系统会生成 Mock 检测结果以支持前端演示流程，避免用户看到空白错误页。Mock 结果包含合理的统计数据（如 98.67% 的 SVM 过滤率、带宽压降 78.5% 等）和两个示例威胁记录，确保演示流程可以继续展示结果页面。

```python
# HTTP 错误时的降级逻辑
except httpx.HTTPError as exc:
    logger.warning(
        "[Task %s] Edge-agent unavailable for %s, using mock result: %s",
        task_id,
        edge_id,
        exc,
    )
    # 更新阶段以提供视觉反馈
    tasks[task_id]["stage"] = "llm_inference"
    tasks[task_id]["progress"] = 75
    tasks[task_id]["message"] = "大模型正在进行 Token 推理"
    await asyncio.sleep(1)
    # 返回 Mock 结果
    mock_result = generate_mock_result(task_id, original_size)
    return {"status": "completed", "result": mock_result}
```

这种降级策略在开发环境、网络隔离环境或 Edge Agent 重启期间提供了更好的用户体验，但生产环境应监控日志中的 `Edge-agent unavailable` 警告，及时识别服务异常。

Sources: [main.py](console/backend/app/main.py#L300-L350), [main.py](console/backend/app/main.py#L454-L540)

## 任务状态管理

Console 后端使用内存字典 `tasks` 管理所有检测任务的生命周期，任务 ID 使用 UUID v4 生成。每个任务记录包含以下字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `status` | string | 任务状态：`pending`/`processing`/`completed`/`failed` |
| `stage` | string | 当前阶段：`pending`/`flow_reconstruction`/`svm_filtering`/`llm_inference`/`completed`/`failed` |
| `progress` | int | 进度百分比（0-100） |
| `message` | string | 用户友好的阶段描述 |
| `filename` | string | 原始文件名 |
| `original_size` | int | 原始文件字节数 |
| `created_at` | string | 任务创建时间（ISO 8601 格式） |
| `result` | object | 检测结果 JSON（仅 `completed` 状态） |
| `error` | string | 错误信息（仅 `failed` 状态） |
| `edge_id` | string | 主 Edge ID |
| `broadcast_enabled` | bool | 是否启用广播模式 |
| `target_edge_ids` | list | 广播目标 Edge ID 列表 |
| `edge_results` | dict | 各 Edge 检测结果（广播模式） |
| `edge_failures` | dict | 失败 Edge 的错误信息（广播模式） |

任务状态通过 `/api/status/{task_id}` 端点暴露给前端，支持前端实现进度条和阶段提示。文件上传后立即删除临时文件，避免磁盘空间泄漏（在 `finally` 块中确保清理）。

Sources: [main.py](console/backend/app/main.py#L147-L160), [main.py](console/backend/app/main.py#L250-L280)

## 与前端集成

前端通过 `api/client.ts` 中的 `startDemoDetection()` 函数调用后端接口，该函数接收四个参数：`sampleId`（样本 ID）、`edgeId`（默认 `edge1`）、`broadcastEnabled`（默认 `false`）、`broadcastEdgeIds`（默认空数组）。前端 UI 应提供 Edge 选择器和广播模式开关，用户选择后再传递给 API 客户端。

```typescript
export async function startDemoDetection(
  sampleId: string,
  edgeId: string = 'edge1',
  broadcastEnabled: boolean = false,
  broadcastEdgeIds: string[] = [],
): Promise<DetectionResponse> {
  const response = await fetch(`${API_BASE}/detect-demo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      sample_id: sampleId,
      edge_id: edgeId,
      broadcast_enabled: broadcastEnabled,
      broadcast_edge_ids: broadcastEdgeIds,
    }),
  })
  // ... error handling
  return response.json()
}
```

前端需要区分"普通检测"和"广播模式"的 UI 呈现：普通检测显示单一 Edge 的结果，广播模式显示各 Edge 的结果对比表格。`TaskStatus` 接口包含 `broadcast_enabled` 和 `target_edge_ids` 字段，前端应据此调整展示逻辑。

Sources: [client.ts](console/frontend/src/api/client.ts#L45-L70), [api.ts](console/frontend/src/types/api.ts#L1-L50)

## 配置最佳实践

### 开发环境

开发环境通常使用 Docker Compose 启动单 Edge 部署，使用默认服务名 `http://edge-agent:8002` 即可。环境变量配置最小化：

```bash
# docker-compose.yml
environment:
  - EDGE_AGENT_URL=http://edge-agent:8002
  - CENTRAL_AGENT_URL=http://central-agent:8003
```

### 多 Edge 生产环境

多 Edge 生产环境需要显式配置 `EDGE_URL_MAP`，确保每个 Edge 都有唯一的 ID 和可达的 URL：

```bash
# docker-compose.yml 或 .env
environment:
  - EDGE_URL_MAP=edge1=http://192.168.1.10:8002,edge2=http://192.168.1.11:8002,edge3=http://192.168.1.12:8002
  - CENTRAL_AGENT_URL=http://central-agent:8003
  - EDGE_AGENT_POLL_MAX_ATTEMPTS=1200
```

`EDGE_AGENT_POLL_MAX_ATTEMPTS` 应根据网络延迟和文件大小调整，默认 600 秒（10 分钟）适用于大多数场景，超大文件检测可能需要增加到 1200 秒或更高。

Sources: [deployment.md](docs/references/deployment.md#L60-L95), [docker-compose.yml](docker-compose.yml#L251)

## 扩展阅读

本文档聚焦于 Console 后端的请求路由与分发机制，相关主题可在以下页面找到更深入的内容：

- **[中心客户端代理模式](30-zhong-xin-ke-hu-duan-dai-li-mo-shi)**：Console 后端如何代理 Central Agent 的控制面 API，包括全网研判和案件管理
- **[服务通信白名单与边界约束](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)**：各服务间的通信拓扑和端口暴露策略
- **[多 Edge 协同模式部署](4-duo-edge-xie-tong-mo-shi-bu-shu)**：多边缘节点的 Docker Compose 部署配置