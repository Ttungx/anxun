本页面深入剖析控制台前端如何实时呈现边缘检测流水线的执行状态，以及全链路任务追踪机制的设计原理。系统通过**状态机驱动**的可视化组件、**轮询式状态同步**和**分层视图模型**，实现了毫秒级响应的检测链路可观测性，为运维人员提供直观的任务进度感知能力。

## 架构概览：三层协同的状态传递链

流水线可视化的核心挑战在于**前端组件状态**、**控制台后端任务编排**、**边缘智能体工作流执行**三个层次的状态一致性。系统采用单向数据流设计，通过 RESTful 轮询机制实现状态同步，确保用户界面始终反映真实的检测进度。

```mermaid
sequenceDiagram
    participant User as 用户界面
    participant Frontend as React 组件
    participant Console as 控制台后端
    participant Edge as Edge Agent
    
    User->>Frontend: 提交 PCAP 样本
    Frontend->>Console: POST /api/detect
    Console->>Edge: 转发检测请求
    Console-->>Frontend: 返回 task_id
    Frontend->>Frontend: 启动 1 秒轮询定时器
    
    loop 每秒轮询
        Frontend->>Console: GET /api/status/{task_id}
        Console->>Edge: GET /api/status/{edge_task_id}
        Edge-->>Console: 返回 stage/progress/message
        Console-->>Frontend: 映射后的状态快照
        Frontend->>Frontend: 更新 PipelinePanel/WorkflowChain
    end
    
    Edge->>Edge: 完成检测，生成结果
    Edge-->>Console: 返回最终状态
    Frontend->>Console: GET /api/result/{task_id}
    Console-->>Frontend: 完整检测结果
    Frontend->>Frontend: 渲染 ResultArchive 组件
```

Sources: [client.ts](console/frontend/src/api/client.ts#L48-L65) [main.py](console/backend/app/main.py#L260-L340) [main.py](edge-agent/app/main.py#L390-L590)

## 状态机设计：六阶段检测生命周期

边缘智能体通过**TaskStage 枚举**定义检测流水线的六个阶段，每个阶段对应明确的进度百分比和状态消息，前端通过 PipelineStage 类型别名与后端保持契约同步。

| 阶段标识 | 显示名称 | 进度区间 | 核心职责 | 状态转换条件 |
|---------|---------|---------|---------|------------|
| `pending` | 等待处理 | 0% | 任务入队，准备接管样本 | PCAP 文件上传完成 |
| `flow_reconstruction` | 流重组 | 10-25% | 五元组提取、会话重建、双重截断 | PCAP 解析完成 |
| `svm_filtering` | SVM 初筛 | 30-60% | 统计特征提取、正常流过滤 | 所有流完成 SVM 分类 |
| `llm_inference` | LLM 推理 | 65-90% | 跨模态分词、语义分类、守卫纠偏 | 所有异常流完成推理 |
| `completed` | 结果归档 | 100% | 威胁档案生成、中心上报、缓存写入 | 检测结果已生成 |
| `failed` | 流程中断 | 0% | 错误捕获、状态回滚、日志记录 | 任意阶段异常 |

状态机采用**单调递进**设计，一旦进入 `completed` 或 `failed` 终态，任务不可逆转。前端通过 `activeStage` 与 `progress` 双维度状态实现进度条动画和阶段高亮。

Sources: [main.py](edge-agent/app/main.py#L83-L94) [PipelinePanel.tsx](console/frontend/src/components/PipelinePanel.tsx#L10-L22) [WorkflowChain.tsx](console/frontend/src/components/WorkflowChain.tsx#L8-L20)

## 前端组件层：声明式可视化架构

### PipelinePanel：进度卡片组件

**PipelinePanel** 是单任务进度展示的核心组件，接收三个属性：`stage`（当前阶段）、`progress`（百分比）、`message`（自定义消息）。组件内部通过**STAGES 常量表**将枚举值映射为人类可读的标签和详细说明，并通过 CSS 模块实现视觉状态切换。

```tsx
const STAGES: { id: PipelineStage; label: string; detail: string }[] = [
  { id: 'pending', label: '等待处理', detail: '任务进入队列，准备接管样本。' },
  { id: 'flow_reconstruction', label: '流重组', detail: '复原会话并构建后续分析上下文。' },
  { id: 'svm_filtering', label: 'SVM 初筛', detail: '快速丢弃正常流，控制推理开销。' },
  { id: 'llm_inference', label: 'LLM 推理', detail: '对可疑流进行语义分类与标签判定。' },
  { id: 'completed', label: '结果归档', detail: '生成异常档案与压降汇总。' },
  { id: 'failed', label: '流程中断', detail: '本次任务未能完成，需要重新提交样本。' },
]
```

组件通过**进度轨道**和**阶段列表**两个视觉层呈现状态：顶部卡片展示当前阶段的摘要信息与百分比数字，底部列表以静默方式展示全链路阶段，当前阶段通过 `itemActive` CSS 类高亮。

Sources: [PipelinePanel.tsx](console/frontend/src/components/PipelinePanel.tsx#L10-L55) [PipelinePanel.module.css](console/frontend/src/components/PipelinePanel.module.css#L1-L90)

### WorkflowChain：检测链路视图

**WorkflowChain** 组件从**视图模型层**获取预构建的阶段列表，通过 `activeStage` 属性实现当前阶段的视觉锚定。组件采用**索引映射策略**：将 PipelineStage 枚举映射到视图模型的条目 ID，确保即使后端新增阶段，前端仅需扩展常量表而无需重构渲染逻辑。

组件的核心渲染逻辑是将 `items` 数组映射为带有序号的链路条目，通过 `aria-current="step"` 属性增强无障碍访问性，并通过 `data-state` 属性为自动化测试提供状态钩子。

Sources: [WorkflowChain.tsx](console/frontend/src/components/WorkflowChain.tsx#L12-L62) [view-models.ts](console/frontend/src/lib/view-models.ts#L44-L72)

### TaskSummary：任务状态摘要

**TaskSummary** 组件聚焦于**当前任务的运行时指标**展示，通过 `heroMetrics` 数组接收视图模型预计算的键值对。组件在检测完成后展示实际运行指标（异常流量数、带宽压降率、推理耗时），在待命状态展示静态配置信息（处理模式、分析链路、输出目标）。

Sources: [TaskSummary.tsx](console/frontend/src/components/TaskSummary.tsx#L1-L36) [view-models.ts](console/frontend/src/lib/view-models.ts#L83-L109)

## 视图模型层：状态转换与数据塑造

**视图模型**负责将底层 API 响应转换为组件可直接消费的展示数据，承担**数据规整**和**业务逻辑封装**职责。系统定义两个核心视图模型构建函数：

### buildConsoleViewModel：控制台任务状态映射

该函数接收 `appState`、`stage`、`message`、`result`、`error` 五个原始状态参数，输出 `stateLabel`（状态文本）和 `heroMetrics`（指标卡片数组）。核心逻辑是通过**条件分支**实现结果驱动与配置驱动的双重展示模式：当 `result` 存在时，提取 `statistics` 和 `metrics` 字段构建运行时指标；否则返回静态配置摘要。

```typescript
export function buildConsoleViewModel(input: ConsoleViewModelInput): ConsoleViewModel {
  if (!input.result) {
    return {
      stateLabel: APP_STATE_LABEL[input.appState],
      heroMetrics: [
        { label: '处理模式', value: '边缘侧预检' },
        { label: '分析链路', value: 'SVM + LLM' },
        { label: '输出目标', value: '威胁档案' },
      ],
    }
  }
  return {
    stateLabel: APP_STATE_LABEL[input.appState],
    heroMetrics: [
      { label: '异常流量', value: String(input.result.statistics.anomaly_flows_detected) },
      { label: '压降节省', value: `${input.result.metrics.bandwidth_saved_percent.toFixed(1)}%` },
      { label: '推理耗时', value: `${(input.result.meta.processing_time_ms / 1000).toFixed(2)}s` },
    ],
  }
}
```

Sources: [view-models.ts](console/frontend/src/lib/view-models.ts#L83-L109)

### buildOverviewViewModel：系统总览数据聚合

该函数专注于**系统级概览数据**的构建，将检测结果转换为 `evidenceCards`（证据卡片）、`pipeline`（流水线阶段）、`architectureCards`（架构卡片）、`systemCards`（系统信息）四个维度。函数通过**管道阶段常量表 PIPELINE**为 WorkflowChain 组件提供稳定的渲染数据源，确保即使检测结果为空，流水线视图依然可以展示完整阶段列表。

Sources: [view-models.ts](console/frontend/src/lib/view-models.ts#L112-L153)

## 状态同步机制：轮询与版本控制

### 轮询状态机实现

前端通过**pollStatus 回调函数**实现任务状态的周期性同步，核心设计要点包括：

1. **请求版本控制**：通过 `requestVersionRef` 引用追踪当前请求版本号，确保用户取消任务或切换样本后，旧版本的异步回调不会污染新状态
2. **活跃任务追踪**：通过 `activeTaskRef` 引用锁定当前轮询的 `task_id`，避免多个任务并发轮询导致状态混乱
3. **连续错误熔断**：累计三次请求失败后自动终止轮询并切换到 `failed` 状态，防止网络抖动导致无限重试

```typescript
const pollStatus = useCallback(async (nextTaskId: string, requestVersion: number) => {
  activeTaskRef.current = nextTaskId
  let consecutiveErrors = 0

  const poll = async (): Promise<boolean> => {
    if (activeTaskRef.current !== nextTaskId || requestVersionRef.current !== requestVersion) {
      return true // 版本不匹配，终止轮询
    }

    try {
      const status = await getTaskStatus(nextTaskId)
      // 更新前端状态...
      if (status.stage === 'completed' || status.stage === 'failed') {
        clearPolling()
        return true // 终态，终止轮询
      }
      return false // 继续轮询
    } catch (error) {
      consecutiveErrors += 1
      if (consecutiveErrors >= 3) {
        setAppState('failed')
        clearPolling()
        return true
      }
      return false
    }
  }

  // 递归轮询，间隔 1 秒
  const loop = async () => {
    const done = await poll()
    if (!done && activeTaskRef.current === nextTaskId) {
      pollTimeoutRef.current = window.setTimeout(loop, 1000)
    }
  }
  await loop()
}, [clearPolling])
```

Sources: [App.tsx](console/frontend/src/App.tsx#L206-L266)

### 任务生命周期管理

控制台后端通过**全局任务字典**维护所有检测任务的状态快照，每个任务记录包含 `task_id`、`status`、`stage`、`progress`、`message`、`result`、`error` 等字段。后端接收边缘智能体的状态更新后，执行**阶段映射**和**进度校准**，确保前端展示的进度百分比与实际执行进度一致。

```python
stage_mapping = {
    "pending": ("pending", 0, "等待处理"),
    "flow_reconstruction": ("flow_reconstruction", 25, "正在提取五元组、重组流"),
    "svm_filtering": ("svm_filtering", 50, "SVM 初筛丢弃正常流量"),
    "llm_inference": ("llm_inference", 75, "大模型正在进行 Token 推理"),
    "completed": ("completed", 100, "检测完成"),
    "failed": ("failed", 0, "检测失败"),
}
```

Sources: [main.py](console/backend/app/main.py#L294-L343)

## 边缘智能体工作流执行引擎

### 五阶段流水线编排

边缘智能体的 **run_detection_pipeline** 函数实现了检测流水线的核心编排逻辑，通过**显式状态更新**在每个阶段转换时同步更新 `task.status`、`task.stage`、`task.progress`、`task.message` 四个字段，为前端提供细粒度进度感知。

```python
async def run_detection_pipeline(task_id: str):
    # 阶段1：流重组
    task.status = TaskStage.FLOW_RECONSTRUCTION
    task.progress = 10
    task.message = "正在提取五元组、重组流"
    flows, pcap_stats = flow_processor.process_pcap(task.pcap_path)
    
    # 阶段2-3：SVM 初筛
    task.status = TaskStage.SVM_FILTERING
    task.progress = 30
    for i, flow in enumerate(flows):
        svm_result = await call_svm_service(features)
        progress = 30 + int((i / total_flows) * 30)
        task.progress = min(progress, 60)
    
    # 阶段4-5：LLM 推理
    task.status = TaskStage.LLM_INFERENCE
    task.progress = 65
    for i, anomaly in enumerate(anomaly_flows):
        content = await model_client.classify(prompt)
        progress = 65 + int((i / len(anomaly_flows)) * 25)
        task.progress = min(progress, 90)
    
    # 终态：完成或失败
    task.status = TaskStage.COMPLETED
    task.progress = 100
```

Sources: [main.py](edge-agent/app/main.py#L395-L590)

### 异常处理与状态回滚

工作流执行过程中捕获**HTTPException**和**通用异常**，在异常分支中将任务状态强制设置为 `failed`，并记录详细错误信息。关键设计是**后台任务中捕获的 HTTPException 不再向 ASGI 层抛出**，避免 "response already started" 错误导致前端轮询无法获取终态。

Sources: [main.py](edge-agent/app/main.py#L670-L699)

## 组件交互与数据流全景

| 层次 | 数据结构 | 更新频率 | 通信方式 | 职责边界 |
|-----|---------|---------|---------|---------|
| 前端组件层 | `PipelineStage`, `progress`, `message` | 每秒 | 状态属性传递 | 渲染进度卡片、链路视图、指标摘要 |
| 视图模型层 | `ConsoleViewModel`, `OverviewViewModel` | 按需 | 函数调用 | 状态映射、数据规整、业务逻辑封装 |
| API 客户端层 | `TaskStatus`, `DetectionResult` | 每秒 | HTTP 轮询 | 状态查询、结果获取、错误处理 |
| 控制台后端 | 全局 `tasks` 字典 | 按需 | 内存存储 | 任务编排、状态代理、结果缓存 |
| 边缘智能体 | `TaskStage` 枚举、`Task` 数据类 | 每阶段 | 异步更新 | 流水线执行、状态推进、结果生成 |

Sources: [api.ts](console/frontend/src/types/api.ts#L1-L50) [main.py](console/backend/app/main.py#L158-L195) [main.py](edge-agent/app/main.py#L156-L180)

## 进阶阅读建议

若需深入理解边缘智能体的流重组与特征提取机制，推荐阅读 [流重组与双重截断机制](8-liu-zhong-zu-yu-shuang-zhong-jie-duan-ji-zhi)。若需了解检测结果的威胁档案结构与中心上报流程，可参考 [证据回拉与动作下发机制](12-zheng-ju-hui-la-yu-dong-zuo-xia-fa-ji-zhi)。若需探索案件复核与跨边缘关联分析的实现细节，建议继续阅读 [案件编排与复核闭环](10-an-jian-bian-pai-yu-fu-he-bi-huan)。