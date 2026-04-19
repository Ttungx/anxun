控制台前端采用 **React 18 + TypeScript + Vite** 技术栈构建，无外部状态管理库依赖，完全依赖 React 内置的 hooks 机制实现状态流转与组件通信。架构设计遵循 **容器-展示分离** 模式，App.tsx 作为顶层状态协调器，管理全局状态并下发数据，子组件专注于展示与用户交互。数据流向采用 **单向数据流** 原则，通过 props 向下传递状态，通过回调函数向上冒泡事件，确保状态变更可追溯、可预测。

## 架构概览与组件职责

前端采用分层架构，将 **API 通信层**、**状态管理层**、**视图模型层** 和 **组件展示层** 清晰分离，每层职责单一，通过 TypeScript 类型系统强制约束接口契约。API 客户端封装所有后端请求，返回类型化的 Promise；App 容器管理全局状态与异步调度；视图模型函数将原始数据转换为显示友好格式；组件专注于渲染与交互逻辑。

```mermaid
graph TB
    subgraph "数据流向"
        A[用户交互] --> B[事件回调]
        B --> C[App 容器状态更新]
        C --> D[重新渲染]
        D --> E[视图模型转换]
        E --> F[组件 Props 更新]
        F --> G[UI 渲染]
    end
    
    subgraph "分层架构"
        H[API 客户端<br/>api/client.ts] --> I[状态管理<br/>App.tsx Hooks]
        I --> J[视图模型<br/>lib/view-models.ts]
        J --> K[展示组件<br/>components/*]
    end
    
    subgraph "状态切片"
        L[任务状态<br/>taskId, stage, progress]
        M[边缘节点<br/>edges, reports, analysis]
        N[案件复核<br/>cases, corrections, review]
        O[演示样本<br/>demoSamples, upload]
    end
    
    I -.-> L
    I -.-> M
    I -.-> N
    I -.-> O
```

**核心组件层次结构**：SidebarNav 和 PageHeader 构成应用骨架，提供三级导航（系统总览、检测工作台、威胁归档）；UploadWorkspace 和 DemoSampleLibrary 作为输入组件，负责样本接入与模式切换；PipelinePanel 和 WorkflowChain 实时可视化检测流水线状态；ResultArchive 和 CaseReviewPanel 承担结果展示与案件复核职责。每个组件通过 **控制反转** 模式接收数据与回调，自身不持有业务状态，仅维护本地 UI 状态（如 UploadWorkspace 的文件选择状态）。

Sources: [App.tsx](console/frontend/src/App.tsx#L1-L200), [api/client.ts](console/frontend/src/api/client.ts#L1-L50), [SidebarNav.tsx](console/frontend/src/components/SidebarNav.tsx#L1-L52)

## 状态管理模式与数据流

App.tsx 采用 **useState + useCallback + useRef** 组合实现完整的状态管理生命周期。顶层维护 30+ 个状态切片，涵盖应用状态（section、appState）、任务执行（taskId、stage、progress、result）、边缘节点（edges、selectedEdgeId、edgeReports）、案件复核（cases、selectedCaseId、corrections）和演示样本（demoSamples、sampleSource）等维度。所有异步操作通过 **async/await** 封装，配合 loading/error 状态实现 UI 反馈。

```typescript
// App.tsx 状态定义示例
const [section, setSection] = useState<AppSection>('overview')
const [appState, setAppState] = useState<AppState>('idle')
const [taskId, setTaskId] = useState<string | null>(null)
const [stage, setStage] = useState<PipelineStage>('pending')
const [progress, setProgress] = useState(0)
const [edges, setEdges] = useState<EdgeSummary[]>([])
const [cases, setCases] = useState<CaseSummary[]>([])
```

**轮询机制与版本控制**：任务状态轮询采用 **pollStatus + requestVersionRef** 模式，通过 useRef 跟踪当前活跃任务 ID 和请求版本号，避免组件卸载后继续更新状态导致的内存泄漏。clearPolling 函数清除定时器，invalidateRequests 函数递增版本号并中断所有进行中的请求，确保新任务启动时旧请求立即失效。这种模式比传统的 AbortController 更轻量，同时提供更细粒度的控制。

```typescript
// 轮询控制逻辑
const pollTimeoutRef = useRef<number | null>(null)
const activeTaskRef = useRef<string | null>(null)
const requestVersionRef = useRef(0)

const clearPolling = useCallback(() => {
  if (pollTimeoutRef.current !== null) {
    window.clearTimeout(pollTimeoutRef.current)
    pollTimeoutRef.current = null
  }
  activeTaskRef.current = null
}, [])

const invalidateRequests = useCallback(() => {
  requestVersionRef.current += 1
  clearPolling()
}, [clearPolling])
```

**状态提升策略**：所有跨组件共享的状态均提升至 App.tsx，子组件仅持有瞬时 UI 状态。例如 UploadWorkspace 组件内部维护 selectedFile 状态（用于文件校验与预览），但上传动作触发后立即调用父组件传入的 onUpload 回调，将文件传递给顶层处理。这种模式确保状态来源唯一，避免多个组件各自管理相同数据导致的同步问题。

Sources: [App.tsx](console/frontend/src/App.tsx#L64-L133), [App.tsx](console/frontend/src/App.tsx#L133-L200), [UploadWorkspace.tsx](console/frontend/src/components/UploadWorkspace.tsx#L1-L50)

## 组件分类与职责边界

前端组件按职责分为 **容器组件**、**展示组件** 和 **功能组件** 三类。App.tsx 作为唯一容器组件，负责状态管理、数据获取、轮询调度和错误处理；展示组件（如 ResultArchive、CaseReviewPanel）专注于数据渲染与样式，通过 props 接收完全确定性的输入；功能组件（如 UploadWorkspace、PipelinePanel）处理用户交互并触发回调，自身不持久化业务状态。

| 组件类型 | 代表组件 | 状态职责 | Props 特征 | 副作用 |
|---------|---------|---------|-----------|--------|
| **容器组件** | App.tsx | 管理全局状态、协调 API 调用 | 接收外部注入（当前无） | useEffect 数据获取、定时轮询 |
| **展示组件** | ResultArchive, TaskSummary | 无业务状态，纯渲染 | 数据 + 可选回调 | 无副作用，纯函数式渲染 |
| **功能组件** | UploadWorkspace, DemoSampleLibrary | 持有 UI 状态（文件选择、选中项） | 回调函数 + 配置参数 | 触发回调，不直接调用 API |
| **骨架组件** | SidebarNav, PageHeader | 仅持有导航状态（activeSection） | 导航回调 + 状态标记 | 触发导航切换回调 |

**UploadWorkspace 组件分析**：作为功能组件典型代表，该组件内部维护 selectedFile 和 validationMessage 两个 UI 状态，通过 acceptFile 函数校验文件格式，通过 handleUpload 回调触发父组件的 onUpload 处理。组件接收 disabled 和 isBusy 两个控制标志，实现加载状态与交互禁用的 UI 反馈。所有业务逻辑（上传请求、状态更新）均委托给父组件，自身职责边界清晰。

```typescript
type UploadWorkspaceProps = {
  disabled: boolean
  isBusy: boolean
  onUpload: (file: File) => Promise<boolean>
}

// 内部状态仅用于 UI 反馈
const [selectedFile, setSelectedFile] = useState<File | null>(null)
const [validationMessage, setValidationMessage] = useState<string | null>(null)
```

**PipelinePanel 组件分析**：该组件为纯展示组件，接收 stage、progress、message 三个 props，完全依赖外部数据驱动渲染。组件内部定义 STAGES 常量，将流水线阶段映射为显示标签与详细说明，通过匹配当前 stage 高亮对应步骤。该组件无任何副作用，无内部状态，适合作为纯函数组件（Pure Component）进行优化。

Sources: [UploadWorkspace.tsx](console/frontend/src/components/UploadWorkspace.tsx#L5-L93), [PipelinePanel.tsx](console/frontend/src/components/PipelinePanel.tsx#L1-L55), [ResultArchive.tsx](console/frontend/src/components/ResultArchive.tsx#L1-L100)

## 视图模型层与数据转换

lib/view-models.ts 提供 **纯函数式视图模型**，将 API 响应数据转换为 UI 友好格式。该文件定义 AppState、ConsoleViewModel、OverviewViewModel 等类型，通过 buildConsoleViewModel、buildOverviewViewModel、buildIncidentCards 等函数实现数据转换。视图模型函数无副作用，输入确定则输出确定，适合单元测试与性能优化（如 useMemo 缓存）。

```typescript
// 视图模型转换示例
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

**视图模型设计原则**：视图模型仅处理 **数据格式化与衍生计算**，不包含业务逻辑与异步操作。例如 formatBytes 函数将字节数转换为人类可读格式（B/KB/MB），buildIncidentCards 函数将 Incident 数组转换为 IncidentCard 数组（提取 headline、riskLevel、topEvidenceSignals 等显示字段）。所有格式化逻辑集中在视图模型层，避免组件内部散落字符串处理代码，提高可维护性。

**类型安全的数据契约**：types/api.ts 定义完整的 API 响应类型，包括 TaskStatus、DetectionResult、CaseDetail、EdgeReportHistoryItem 等。每个字段均有明确类型标注，可选字段使用 `?` 标记，联合类型（如 PipelineStage）通过字面量类型约束。API 客户端函数返回类型化的 Promise，确保编译期捕获类型错误。

```typescript
export type PipelineStage =
  | 'pending'
  | 'flow_reconstruction'
  | 'svm_filtering'
  | 'llm_inference'
  | 'completed'
  | 'failed'

export interface DetectionResult {
  meta: {
    task_id: string
    timestamp: string
    processing_time_ms: number
  }
  statistics: {
    total_flows: number
    anomaly_flows_detected: number
    bandwidth_reduction: string
  }
  threats: Threat[]
  incidents?: Incident[]
}
```

Sources: [view-models.ts](console/frontend/src/lib/view-models.ts#L1-L120), [types/api.ts](console/frontend/src/types/api.ts#L1-L100), [api/client.ts](console/frontend/src/api/client.ts#L1-L60)

## 异步操作与错误处理

API 客户端采用 **async/await + try-catch** 模式封装所有网络请求，统一返回类型化的 Promise。每个请求函数检查 response.ok，失败时解析错误详情并抛出 Error。App.tsx 在调用 API 时通过 try-catch 捕获异常，设置对应的 error 状态（如 demoSamplesError、edgesError），并在 UI 中展示错误消息。这种模式将错误处理逻辑集中在顶层，子组件无需关心异常流。

```typescript
// API 客户端错误处理
export async function getTaskStatus(taskId: string): Promise<TaskStatus> {
  const response = await fetch(`${API_BASE}/status/${taskId}`)
  
  if (!response.ok) {
    throw new Error('Task not found')
  }
  
  return response.json()
}

// App.tsx 调用示例
try {
  const status: TaskStatus = await getTaskStatus(nextTaskId)
  // 更新状态...
} catch (err) {
  setError(err instanceof Error ? err.message : 'Unknown error')
  setAppState('failed')
}
```

**轮询状态机**：pollStatus 函数实现状态机模式，通过递归 setTimeout 调度下次轮询。函数检查 activeTaskRef 与 requestVersionRef，确保仅在任务有效且版本匹配时继续轮询。轮询中断条件包括：任务完成（stage 为 completed）、任务失败（stage 为 failed）、任务 ID 变更（activeTaskRef 与 taskId 不匹配）、请求版本变更（requestVersionRef 变化）。连续错误超过阈值时停止轮询并标记失败状态。

```typescript
const poll = async (): Promise<boolean> => {
  if (activeTaskRef.current !== nextTaskId || requestVersionRef.current !== requestVersion) {
    return true // 任务已变更，停止轮询
  }

  try {
    const status: TaskStatus = await getTaskStatus(nextTaskId)
    consecutiveErrors = 0 // 重置错误计数

    if (status.stage === 'completed' || status.stage === 'failed') {
      // 任务结束，获取结果
      const result = await getTaskResult(nextTaskId)
      setResult(result)
      setAppState(status.stage === 'completed' ? 'completed' : 'failed')
      return true
    }

    // 更新进度并继续轮询
    setStage(status.stage)
    setProgress(status.progress)
    pollTimeoutRef.current = window.setTimeout(poll, 1000)
    return false
  } catch (err) {
    consecutiveErrors += 1
    if (consecutiveErrors >= 3) {
      // 连续失败，停止轮询
      setError('任务状态查询失败')
      setAppState('failed')
      return true
    }
    // 临时错误，继续轮询
    pollTimeoutRef.current = window.setTimeout(poll, 1000)
    return false
  }
}
```

**加载状态管理模式**：每个异步操作对应三个状态变量：**data**（成功结果）、**loading**（加载标志）、**error**（错误消息）。例如 demoSamples 对应 demoSamplesLoaded、demoSamplesLoading、demoSamplesError。UI 根据这三个状态展示不同界面：loading 为 true 时显示加载指示器，error 非 null 时显示错误提示，否则渲染数据。这种三元状态模式确保 UI 反馈及时且准确。

Sources: [api/client.ts](console/frontend/src/api/client.ts#L30-L50), [App.tsx](console/frontend/src/App.tsx#L133-L250), [view-models.ts](console/frontend/src/lib/view-models.ts#L60-L120)

## 样式架构与组件设计

项目采用 **CSS Modules** 实现样式隔离，每个组件对应一个 `.module.css` 文件，通过 `import styles from './ComponentName.module.css'` 导入作用域化的样式类名。CSS 类名在编译时转换为带有唯一哈希后缀的形式（如 `card_1x2y3`），避免全局污染。样式变量通过 `:root` 定义在 index.css 中，包括 --primary-color、--border-color、--bg-primary 等，确保主题一致性。

```css
/* UploadWorkspace.module.css 示例 */
.card {
  display: grid;
  gap: 16px;
  padding: 24px;
  border: 1px solid var(--border-color);
  border-radius: 12px;
  background: var(--bg-primary);
}

.primaryButton {
  border: 1px solid var(--primary-color);
  background: var(--primary-color);
  color: var(--primary-contrast);
  transition: background 150ms ease;
}
```

**组件 Props 设计模式**：组件 Props 接口遵循 **最小知识原则**，仅接收必要的数据与回调。例如 CaseReviewPanel 接收 16 个 props，包括 cases、selectedCaseId、corrections 等数据，以及 onSelectCase、onRefreshReview 等回调。所有 props 均有明确类型定义，可选 props 使用 `?` 标记并提供默认值。组件内部不进行数据获取或状态派生，完全依赖父组件提供的数据。

```typescript
type CaseReviewPanelProps = {
  cases: CaseSummary[]
  selectedCaseId: string | null
  selectedCase: CaseDetail | null
  corrections: CorrectionRecord[]
  listLoading: boolean
  detailLoading: boolean
  listError: string | null
  detailError: string | null
  reviewBusy: boolean
  caseEdgeFilter: string
  availableEdgeIds: string[]
  onSelectCase: (caseId: string) => void
  onRefreshReview: () => void
  onCaseEdgeFilterChange: (edgeId: string) => void
}
```

**可访问性设计**：组件遵循 ARIA 规范，使用语义化标签与 ARIA 属性增强可访问性。例如 ResultArchive 使用 `<section aria-label="归档总览">` 标注区域用途，SidebarNav 使用 `<nav aria-label="主导航">` 标注导航栏，按钮使用 `aria-pressed` 标注选中状态。CSS 样式隐藏视觉元素时使用 `.hiddenLabel` 类配合 `position: absolute; clip: rect(0 0 0 0)` 保持屏幕阅读器可访问。

Sources: [UploadWorkspace.module.css](console/frontend/src/components/UploadWorkspace.module.css#L1-L105), [CaseReviewPanel.tsx](console/frontend/src/components/CaseReviewPanel.tsx#L1-L30), [ResultArchive.tsx](console/frontend/src/components/ResultArchive.tsx#L1-L100)

## 测试策略与组件验证

项目使用 **Vitest + Testing Library** 进行单元测试与组件测试，测试文件与源文件同级放置（如 UploadWorkspace.test.tsx）。测试策略覆盖视图模型纯函数、组件渲染逻辑、用户交互流程三个层面。视图模型函数因无副作用且输出确定性，测试覆盖率高；组件测试通过 Testing Library 的 `render` 与 `fireEvent` 模拟用户操作与 DOM 交互。

```typescript
// 视图模型测试示例
test('formatBytes converts bytes to human-readable format', () => {
  expect(formatBytes(512)).toBe('512 B')
  expect(formatBytes(2048)).toBe('2.0 KB')
  expect(formatBytes(1572864)).toBe('1.50 MB')
})

test('buildConsoleViewModel returns default metrics when result is null', () => {
  const input = { appState: 'idle', stage: 'pending', message: '', result: null, error: null }
  const output = buildConsoleViewModel(input)
  expect(output.stateLabel).toBe('待命')
  expect(output.heroMetrics).toHaveLength(3)
})
```

**组件测试模式**：测试库模拟用户行为而非实现细节，通过 `getByText`、`getByRole` 等查询器定位元素，通过 `fireEvent.click` 触发交互。测试验证点包括：渲染输出是否符合预期、props 变化是否触发重渲染、回调函数是否在正确时机被调用。对于异步操作，测试使用 `waitFor` 等待状态更新与 DOM 变化。

```typescript
// 组件测试示例
test('UploadWorkspace calls onUpload when file is selected and submit button clicked', async () => {
  const mockUpload = vi.fn().mockResolvedValue(true)
  const file = new File(['test content'], 'test.pcap', { type: 'application/octet-stream' })
  
  render(<UploadWorkspace disabled={false} isBusy={false} onUpload={mockUpload} />)
  
  const input = screen.getByLabelText(/上传 Pcap 样本/i)
  fireEvent.change(input, { target: { files: [file] } })
  
  const submitButton = screen.getByText('提交检测任务')
  fireEvent.click(submitButton)
  
  await waitFor(() => {
    expect(mockUpload).toHaveBeenCalledWith(file)
  })
})
```

**测试文件组织**：测试文件与源文件同名（扩展名为 .test.tsx），位于相同目录。lib/view-models.test.ts 测试所有视图模型函数；components/*.test.tsx 测试对应组件。测试运行命令为 `npm test`（对应 vitest run），Vitest 配置在 vite.config.ts 中继承 Vite 配置，使用 jsdom 环境模拟浏览器 API。

Sources: [view-models.test.ts](console/frontend/src/lib/view-models.test.ts#L1), [UploadWorkspace.test.tsx](console/frontend/src/components/UploadWorkspace.test.tsx#L1), [package.json](console/frontend/package.json#L15-L18)

## 后续学习路径

本页面已系统阐述 React 组件架构与状态管理模式的实现细节，为理解后续页面内容奠定基础。建议按以下顺序深入：

- **[流水线可视化与任务追踪](28-liu-shui-xian-ke-shi-hua-yu-ren-wu-zhui-zong)**：学习 PipelinePanel 与 WorkflowChain 组件如何可视化五阶段检测流水线，以及任务状态轮询的实时更新机制。

- **[边缘路由与请求分发](29-bian-yuan-lu-you-yu-qing-qiu-fen-fa)**：深入了解后端 API 路由设计，理解前端 API 客户端与后端边缘路由的协作模式。

- **[案件查询与复核接口](23-an-jian-cha-xun-yu-fu-he-jie-kou)**：探索 CaseReviewPanel 组件与后端案件复核 API 的集成，理解跨 Edge 关联信号的展示逻辑。