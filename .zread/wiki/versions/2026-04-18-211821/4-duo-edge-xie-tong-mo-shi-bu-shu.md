本页详细介绍探微系统的多边缘节点协同部署架构，阐述如何通过 Docker Compose Profiles 机制实现单 Edge 默认模式与多 Edge 协同模式的灵活切换，以及边缘节点与中心侧之间的通信契约和数据流转机制。

## 多 Edge 架构概览

探微系统采用"1 个共享分类模型服务 + N 个独立边缘检测节点 + 1 个中心研判服务"的三层协同架构。每个 Edge Agent 实例代表校园网中的一个独立网络区域检测点，它们共享同一个中心侧的 LLM 分类推理服务，但各自维护独立的流量数据、检测结果和上报通道。

```mermaid
graph TB
    subgraph "Console Layer"
        Console[Console<br/>3000]
    end
    
    subgraph "Central Analysis Layer"
        CentralAgent[Central Agent<br/>8003]
        ModelService[Central Edge Model Service<br/>8090]
        SVM[SVM Filter Service<br/>8001]
    end
    
    subgraph "Edge Detection Layer"
        Edge1[Edge Agent - edge1<br/>8002]
        Edge2[Edge Agent - edge2<br/>8002]
        Edge3[Edge Agent - edge3<br/>8002]
    end
    
    Console -->|查询/控制| CentralAgent
    Console -->|检测请求| Edge1
    Console -.->|广播模式| Edge2
    Console -.->|广播模式| Edge3
    
    Edge1 -->|上报报告/事件| CentralAgent
    Edge2 -->|上报报告/事件| CentralAgent
    Edge3 -->|上报报告/事件| CentralAgent
    
    Edge1 -->|分类推理| ModelService
    Edge2 -->|分类推理| ModelService
    Edge3 -->|分类推理| ModelService
    
    Edge1 -->|SVM初筛| SVM
    Edge2 -->|SVM初筛| SVM
    Edge3 -->|SVM初筛| SVM
    
    CentralAgent -.->|证据回拉| Edge1
    CentralAgent -.->|证据回拉| Edge2
    CentralAgent -.->|证据回拉| Edge3
```

**核心架构语义**：共享模型服务设计收敛了 vLLM 与 HuggingFace 权重的资源开销，确保所有 Edge 使用相同的分类模型版本，避免模型不一致导致的判定偏差；独立的 Edge 实例允许对不同网络区域实施独立的流量捕获策略，同时通过中心侧实现跨区域威胁关联分析。

Sources: [docker-compose.yml](docker-compose.yml#L1-L328), [系统架构与部署说明.md](docs/比赛文档/系统架构与部署说明.md#L1-L98)

## Edge 实例标识与配置隔离

每个 Edge Agent 实例通过 `EDGE_ID` 环境变量建立唯一身份标识，该标识贯穿整个数据流转链路——从检测报告、事件包到中心侧的案件关联和证据回拉。

**Edge 身份标识配置**：
```yaml
# edge-agent (默认实例)
environment:
  - EDGE_ID=edge1
  - CENTRAL_AGENT_URL=http://central-agent:8003
  
# edge-agent-edge2 (第二区域实例)  
environment:
  - EDGE_ID=edge2
  - CENTRAL_AGENT_URL=http://central-agent:8003
```

**数据隔离机制**：各 Edge 实例挂载独立的 `uploads` 目录，确保捕获的流量文件不会相互覆盖。中心侧的 SQLite 存储通过 `edge_id` 字段隔离不同节点的报告与事件，支持按 Edge 查询历史记录和构建跨 Edge 关联案件。

**环境变量配置表**：

| 环境变量 | 默认值 | 作用域 | 说明 |
|---------|-------|--------|------|
| `EDGE_ID` | `edge1` | Edge Agent | Edge 实例唯一标识，用于报告归属和跨 Edge 关联 |
| `CENTRAL_AGENT_URL` | `http://central-agent:8003` | Edge Agent | 中心侧接收报告的 HTTP 端点 |
| `CENTRAL_AGENT_TIMEOUT_SECONDS` | `5` | Edge Agent | 上报请求超时阈值，失败仅告警不阻断本地检测 |
| `EDGE_CONTEXT_URL_MAP` | `{}` | Central Agent | Edge ID → URL 映射，用于中心侧主动回拉证据 |
| `EDGE_CLIENT_TIMEOUT_SECONDS` | `10` | Central Agent | 中心侧访问 Edge 的超时阈值 |

Sources: [docker-compose.yml](docker-compose.yml#L102-L149), [edge-agent/app/main.py](edge-agent/app/main.py#L118-L120), [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L174-L175)

## 默认单 Edge 定向模式

系统默认行为是"指定哪个 Edge 就向哪个 Edge 投递检测请求"，这是符合生产环境语义的单点检测模式。控制台后端通过 `resolve_edge_targets` 函数确保路由决策的显式性和可预测性。

**单 Edge 路由决策逻辑**：
```python
# 当 broadcast_enabled=False 时，仅返回被选中的单个 edge
def resolve_edge_targets(
    *, 
    selected_edge_id: str,
    broadcast_enabled: bool,
    broadcast_edge_ids: List[str],
    edge_url_map: Dict[str, str],
) -> List[Tuple[str, str]]:
    if broadcast_enabled and broadcast_edge_ids:
        # 广播模式分支
        return [(eid, edge_url_map[eid]) for eid in broadcast_edge_ids if eid in edge_url_map]
    
    # 默认单 Edge 模式
    if selected_edge_id not in edge_url_map:
        raise ValueError(f"Unknown edge_id: {selected_edge_id}")
    
    return [(selected_edge_id, edge_url_map[selected_edge_id])]
```

**API 请求语义**：
```json
{
  "sample_id": "永恒之蓝.pcapng",
  "edge_id": "edge2",
  "broadcast_enabled": false,
  "broadcast_edge_ids": []
}
```

该请求会仅将流量样本投递到 `edge2`，其他 Edge 实例不会收到该检测任务。控制台后端通过 `EDGE_URL_MAP` 环境变量构建 Edge ID 到内部 URL 的映射，默认包含 `edge1`、`edge2`、`edge3` 三个实例的路由条目。

Sources: [console/backend/app/edge_routing.py](console/backend/app/edge_routing.py#L11-L43), [multi-edge-routing-design.md](docs/exec-plans/completed/superpowers-specs/2026-04-17-multi-edge-routing-design.md#L1-L75)

## 显式广播对比模式

当需要对比不同 Edge 对相同样本的检测结果时，可以显式启用广播模式。该模式用于测试验证和模型对比场景，**不是默认的生产检测行为**。

**广播模式触发条件**：
1. `broadcast_enabled=true` 显式启用
2. `broadcast_edge_ids` 列表提供明确的目标 Edge 集合

**广播模式 API 示例**：
```json
{
  "sample_id": "永恒之蓝.pcapng",
  "edge_id": "edge1",
  "broadcast_enabled": true,
  "broadcast_edge_ids": ["edge1", "edge2", "edge3"]
}
```

**路由行为**：系统将同一份流量样本投递到列表中的所有 Edge 实例（edge1、edge2、edge3），每个 Edge 独立执行五阶段检测流程，生成各自的报告和事件并上报到中心侧。控制台前端需要明确标注这是"广播对比模式"，避免与正常单点检测混淆。

**测试验证**：
```python
def test_resolve_edge_targets_broadcast_returns_all_listed_edges(self):
    targets = resolve_edge_targets(
        selected_edge_id="edge1",
        broadcast_enabled=True,
        broadcast_edge_ids=["edge1", "edge2", "edge3"],
        edge_url_map={
            "edge1": "http://edge-agent:8002",
            "edge2": "http://edge-agent-edge2:8002",
            "edge3": "http://edge-agent-edge3:8002",
        },
    )
    # 返回三个 Edge 的路由信息
    self.assertEqual(targets, [
        ("edge1", "http://edge-agent:8002"),
        ("edge2", "http://edge-agent-edge2:8002"),
        ("edge3", "http://edge-agent-edge3:8002"),
    ])
```

Sources: [edge_routing.py](console/backend/app/edge_routing.py#L11-L43), [test_demo_samples.py](console/backend/tests/test_demo_samples.py#L33-L64)

## Docker Compose Profiles 机制

系统通过 Docker Compose 的 `profiles` 特性实现单 Edge 默认部署与多 Edge 协同部署的按需切换。

**默认单 Edge 模式**：
```bash
# 仅启动 edge1，适用于生产环境的单区域检测
docker compose up -d
```
该命令启动以下服务：
- `console` (3000) - 控制台
- `central-agent` (8003) - 中心研判
- `edge-agent` (8002) - 默认边缘节点 edge1
- `central-edge-model-service` (8090) - 共享分类推理
- `svm-filter-service` (8001) - SVM 初筛

**多 Edge 协同模式**：
```bash
# 启动三个 Edge 实例，用于多区域检测和对比验证
docker compose --profile multi-edge up -d
```
该命令额外启动：
- `edge-agent-edge2` (8004→8002) - 第二区域边缘节点
- `edge-agent-edge3` (8005→8002) - 第三区域边缘节点

**服务依赖与健康检查**：
```yaml
edge-agent-edge2:
  profiles: ["multi-edge"]
  depends_on:
    central-edge-model-service:
      condition: service_healthy
    svm-filter-service:
      condition: service_healthy
```
所有 Edge 实例在启动前需等待共享分类模型服务和 SVM 初筛服务通过健康检查，确保检测流程的依赖服务可用。

Sources: [docker-compose.yml](docker-compose.yml#L119-L189), [系统架构与部署说明.md](docs/比赛文档/系统架构与部署说明.md#L61-L75)

## Edge 向 Central 的上报契约

每个 Edge Agent 在完成五阶段检测流程后，通过 `CentralReporter` 组件向中心侧上报两种类型的结构化情报：

**1. 完整报告**：
- 端点：`POST /api/v1/reports`
- 触发时机：检测任务完成时，无论是否检测到威胁
- 内容：包含 `incidents`、`threats`、`statistics`、`metrics` 的完整检测报告
- 去重机制：`report_id` 主键约束，重复上报返回 409 Conflict

**2. 事件包**：
- 端点：`POST /api/v1/events`
- 触发时机：检测到异常流量时，逐个事件上报
- 内容：`EventEnvelope` 结构，包含流身份标识、边缘判定结果、轻量证据摘要和证据回拉句柄
- 案件关联：支持指定 `case_id`，中心侧自动关联到已有案件或创建新案件

**上报流程**：
```python
# Edge Agent 侧的上报逻辑
async def attach_central_reporting(task: Task) -> dict[str, Any]:
    if not task.result:
        return {"status": "skipped", "message": "task.result is empty"}
    
    # 生成唯一的事件 ID 和证据 ID
    event_id = str(uuid4())
    evidence_id = str(uuid4())
    
    # 构建 Event Package
    event_payload = build_event_package(
        result=task.result,
        edge_id=EDGE_ID,
        event_id=event_id,
        flow_id=flow_id,
        session_id=session_id,
        evidence_id=evidence_id,
        available_levels=["summary", "tokens", "packets"],
    )
    
    # 上报到 Central Agent
    report_status = await central_reporter.report_event(event_payload)
    return report_status
```

**失败隔离**：上报失败仅记录告警状态，不阻断 Edge 本地检测流程完成。这是"云边协同"架构的关键设计——边缘侧具备完整的本地检测能力，中心侧作为增强层提供跨区域关联和证据聚合。

Sources: [edge-agent/app/central_reporter.py](edge-agent/app/central_reporter.py#L21-L66), [edge-agent/app/report_mapper.py](edge-agent/app/report_mapper.py#L105-L228), [central-agent/app/main.py](central-agent/app/main.py#L72-L119)

## Central 主动回拉证据机制

中心侧在执行案件复核时，可通过 `EdgeClient` 主动向指定 Edge 请求完整证据数据。该机制依赖 `EDGE_CONTEXT_URL_MAP` 环境变量配置 Edge ID 到内部 URL 的反向映射。

**证据回拉流程**：
```python
# Central Agent 向 Edge 请求证据上下文
async def request_context(
    self, *, 
    edge_id: str,
    event_id: str, 
    evidence_id: str,
    level: str,
) -> dict[str, Any]:
    # 1. 验证 edge_id 合法性
    safe_edge_id = self._validate_edge_id(edge_id)
    
    # 2. 从 EDGE_CONTEXT_URL_MAP 获取 Edge 的内部 URL
    base_url = self._require_base_url(safe_edge_id)
    
    # 3. 调用 Edge 的证据上下文端点
    context_url = f"{base_url}/api/v1/events/{event_id}/context"
    body = await self._fetch_json(
        context_url,
        params={"evidence_id": evidence_id, "level": level},
        edge_id=safe_edge_id,
    )
    return body
```

**环境变量配置**：
```bash
# Central Agent 需要配置 Edge 的反向访问地址
EDGE_CONTEXT_URL_MAP={"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}
```

**证据级别**：
- `summary`：轻量级摘要，包含标签、置信度、五元组等基础信息
- `tokens`：流量分词结果，用于威胁语义分析
- `packets`：完整报文数据，用于深度取证

Sources: [central-agent/app/edge_client.py](central-agent/app/edge_client.py#L22-L72), [edge-agent/app/main.py](edge-agent/app/main.py#L118-L120)

## 跨 Edge 关联分析

中心侧提供单 Edge 分析和全网关联分析两种研判模式，基于已上报的报告数据构建威胁视野。

**单 Edge 分析**：
```http
POST /api/v1/edges/{edge_id}/analyze
Content-Type: application/json

{
  "question": "edge2 最近一小时的异常流量特征是什么？",
  "max_reports": 50
}
```

**全网关联分析**：
```http
POST /api/v1/network/analyze
Content-Type: application/json

{
  "edge_ids": ["edge1", "edge2", "edge3"],
  "max_reports_per_edge": 20,
  "question": "三个区域的威胁分布有何关联？"
}
```

**数据聚合逻辑**：
```python
# Central Agent 聚合多 Edge 报告
report_map = store.network_reports(
    edge_ids=request.edge_ids or None,
    max_reports_per_edge=request.max_reports_per_edge,
)

# 构建跨 Edge 分析的情报包
intel_bundle = {
    "edge_count": len(report_map),
    "edges": {
        edge_id: [item["report"] for item in reports]
        for edge_id, reports in report_map.items()
    },
}
```

该模式允许安全分析师从全网视角审视威胁态势，识别跨区域的攻击行为和横向移动轨迹。

Sources: [central-agent/app/main.py](central-agent/app/main.py#L268-L320), [central-agent/app/storage.py](central-agent/app/storage.py#L45-L105)

## 部署验证与运维要点

**服务健康检查**：
```bash
# 检查所有服务状态
docker compose --profile multi-edge ps

# 验证 Edge 实例数量
docker compose --profile multi-edge ps | grep edge-agent
# 应显示 edge-agent、edge-agent-edge2、edge-agent-edge3 三个容器
```

**Edge 实例唯一性验证**：
```bash
# 查看各 Edge 的身份标识
docker compose exec edge-agent env | grep EDGE_ID
# EDGE_ID=edge1

docker compose exec edge-agent-edge2 env | grep EDGE_ID  
# EDGE_ID=edge2

docker compose exec edge-agent-edge3 env | grep EDGE_ID
# EDGE_ID=edge3
```

**中心侧路由配置验证**：
```bash
# 检查 Central Agent 是否能访问各 Edge
docker compose exec central-agent env | grep EDGE_CONTEXT_URL_MAP
# EDGE_CONTEXT_URL_MAP={"edge1":"http://edge-agent:8002","edge2":"http://edge-agent-edge2:8002","edge3":"http://edge-agent-edge3:8002"}
```

**资源约束**：每个 Edge Agent 实例配置了 500MB 内存上限，多 Edge 部署时需确保宿主机有足够资源（推荐 16GB+ 内存）。

Sources: [docker-compose.yml](docker-compose.yml#L127-L183), [系统架构与部署说明.md](docs/比赛文档/系统架构与部署说明.md#L67-L75)

## 后续阅读

完成多 Edge 协同部署后，建议继续了解：

- **[环境变量配置详解](5-huan-jing-bian-liang-pei-zhi-xiang-jie)**：深入理解各服务组件的配置参数和调优策略
- **[跨 Edge 关联信号分析](11-kua-edge-guan-lian-xin-hao-fen-xi)**：掌握中心侧如何从多 Edge 报告中提取关联威胁
- **[服务通信白名单与边界约束](13-fu-wu-tong-xin-bai-ming-dan-yu-bian-jie-yue-shu)**：了解 Edge-Central 通信的安全契约
- **[端云数据安全红线](14-duan-yun-shu-ju-an-quan-hong-xian)**：掌握跨边数据传输的安全边界和隐私保护机制