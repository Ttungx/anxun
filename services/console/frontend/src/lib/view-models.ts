import type { ActiveTaskSummary, DemoSample, DetectionResult, Incident, PipelineStage } from '../types/api'

export type AppState =
  | 'idle'
  | 'uploading'
  | 'processing'
  | 'stalled'
  | 'completed'
  | 'failed'
  | 'unknown'

interface MetricCard {
  label: string
  value: string
}

interface PipelineItem {
  id: PipelineStage
  label: string
  detail: string
  state: 'done' | 'active' | 'queued' | 'stalled' | 'failed'
}

interface OverviewCard {
  label: string
  value: string
}

interface DemoSampleCard {
  id: string
  title: string
  meta: string
  filename: string
  selected: boolean
}

interface ConsoleViewModel {
  stateLabel: string
  heroMetrics: MetricCard[]
}

interface OverviewViewModel {
  evidenceCards: OverviewCard[]
  pipeline: PipelineItem[]
  architectureCards: OverviewCard[]
  systemCards: OverviewCard[]
}

interface RuntimeSnapshotInput {
  activeTask: ActiveTaskSummary | null
  status: string
  stage: PipelineStage
  overallProgress: number
  stageProgress: number
  stageCounters: Record<string, number>
}

interface ConsoleViewModelInput {
  appState: AppState
  stage: PipelineStage
  message: string
  result: DetectionResult | null
  error: string | null
}

const APP_STATE_LABEL: Record<AppState, string> = {
  idle: '待命',
  uploading: '上传中',
  processing: '分析中',
  stalled: '进度停滞',
  completed: '已完成',
  failed: '异常终止',
  unknown: '状态未知',
}

const PIPELINE: PipelineItem[] = [
  {
    id: 'pending',
    label: '等待处理',
    detail: '任务进入队列，准备接管样本。',
    state: 'queued',
  },
  {
    id: 'packet_intake',
    label: '报文接入',
    detail: '接收样本并推进仿真态流式回放。',
    state: 'queued',
  },
  {
    id: 'flow_sketch',
    label: '流草图',
    detail: '归并轻量流统计，为粗筛建立工作单位。',
    state: 'queued',
  },
  {
    id: 'flow_reconstruction',
    label: '流重建',
    detail: '聚合报文时序与五元组上下文，形成可分析流。',
    state: 'queued',
  },
  {
    id: 'svm_prefilter',
    label: 'SVM 初筛',
    detail: '快速过滤大部分正常流量，压低后续推理成本。',
    state: 'queued',
  },
  {
    id: 'windowed_reassembly',
    label: '窗口重组',
    detail: '将可疑流量封装成混合窗口分析单元。',
    state: 'queued',
  },
  {
    id: 'deep_analysis',
    label: '深度分析',
    detail: '对窗口化候选执行语义推理与标签判定。',
    state: 'queued',
  },
  {
    id: 'archive_report',
    label: '结果归档',
    detail: '输出威胁档案、五元组和压降摘要。',
    state: 'queued',
  },
]

function buildPipelineState(stage: PipelineStage, status: string): PipelineItem[] {
  const stageOrder = PIPELINE.map((item) => item.id)
  const effectiveStage = stage === 'completed' ? 'archive_report' : stage === 'failed' ? 'archive_report' : stage
  const activeIndex = stageOrder.indexOf(effectiveStage)

  return PIPELINE.map((item, index) => {
    let state: PipelineItem['state'] = 'queued'
    if (status === 'failed' && index === Math.max(activeIndex, 0)) {
      state = 'failed'
    } else if (status === 'completed' && index <= Math.max(activeIndex, 0)) {
      state = 'done'
    } else if (index < activeIndex) {
      state = 'done'
    } else if (index === activeIndex) {
      state = status === 'stalled' ? 'stalled' : 'active'
    }

    return {
      ...item,
      state,
    }
  })
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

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

export function buildDemoSampleCards(
  samples: DemoSample[],
  selectedId: string | null,
): DemoSampleCard[] {
  return samples.map((sample) => ({
    id: sample.id,
    title: sample.display_name,
    meta: formatBytes(sample.size_bytes),
    filename: sample.filename,
    selected: sample.id === selectedId,
  }))
}

const ARCHITECTURE_CARDS: OverviewCard[] = [
  { label: '四容器闭环', value: 'Console -> Edge Agent -> SVM / LLM' },
  { label: '推理策略', value: 'SVM 初筛 + LLM 精判' },
  { label: '输出形式', value: '威胁档案与压降摘要' },
]

export function buildOverviewViewModel(
  result: DetectionResult | null,
  runtime?: RuntimeSnapshotInput,
): OverviewViewModel {
  if (!result) {
    if (!runtime?.activeTask) {
      return {
        evidenceCards: [
          { label: '带宽压降', value: '等待首个样本' },
          { label: '异常检出', value: '完成任务后生成' },
          { label: '处理耗时', value: '完成任务后生成' },
        ],
        pipeline: buildPipelineState('pending', 'pending'),
        architectureCards: ARCHITECTURE_CARDS,
        systemCards: [
          { label: '交互入口', value: '前端控制台' },
          { label: '推理链路', value: 'SVM + LLM' },
          { label: '运行形态', value: '边缘检测工作台' },
        ],
      }
    }

    return {
      evidenceCards: [
        { label: '总体进度', value: `${runtime.overallProgress}%` },
        { label: '阶段进度', value: `${runtime.stageProgress}%` },
        { label: '当前样本', value: runtime.activeTask.filename || '进行中任务' },
      ],
      pipeline: buildPipelineState(runtime.stage, runtime.status),
      architectureCards: ARCHITECTURE_CARDS,
      systemCards: [
        { label: '活跃任务', value: runtime.activeTask.task_id },
        { label: '阶段计数', value: String(Object.keys(runtime.stageCounters).length) },
        { label: '运行形态', value: '严格流式恢复视图' },
      ],
    }
  }

  return {
    evidenceCards: [
      { label: '带宽压降', value: `${result.metrics.bandwidth_saved_percent.toFixed(1)}%` },
      {
        label: '异常检出',
        value: `${result.statistics.anomaly_flows_detected} / ${result.statistics.total_flows}`,
      },
      { label: '处理耗时', value: `${(result.meta.processing_time_ms / 1000).toFixed(2)}s` },
    ],
    pipeline: buildPipelineState(runtime?.stage ?? 'completed', runtime?.status ?? 'completed'),
    architectureCards: ARCHITECTURE_CARDS,
    systemCards: [
      { label: '交互入口', value: '前端控制台' },
      { label: '后端协调', value: '任务状态轮询' },
      { label: '结果归档', value: '威胁档案输出' },
    ],
  }
}

export interface IncidentCard {
  incidentId: string
  headline: string
  finalLabel: string
  riskLevel: string
  supportingThreatCount: number
  topEvidenceSignals: string[]
  rationale: string
}

export function buildIncidentCards(incidents: Incident[] | undefined): IncidentCard[] {
  if (!incidents || incidents.length === 0) return []
  return incidents.map((incident) => ({
    incidentId: incident.incident_id,
    headline: incident.headline,
    finalLabel: incident.final_label,
    riskLevel: incident.risk_level,
    supportingThreatCount: incident.supporting_threat_count,
    topEvidenceSignals: incident.top_evidence_signals,
    rationale: incident.rationale,
  }))
}
