import { useCallback, useEffect, useRef, useState } from 'react'
import {
  getCase,
  getCases,
  getCorrections,
  getDemoSamples,
  getEdges,
  getEdgeReports,
  getObservabilitySummary,
  getActiveTasks,
  getLatestEdgeReport,
  getTaskResult,
  getTaskStatus,
  requestHumanReview,
  startDemoDetection,
  startEdgeAnalysis,
  startNetworkAnalysis,
  submitHumanReview,
  triggerCaseReview,
  uploadPcap,
} from './api/client'
import styles from './App.module.css'
import { PageHeader } from './components/PageHeader'
import { SidebarNav, type AppSection } from './components/SidebarNav'
import type { WorkflowProgressPanelProps } from './components/workflow-progress/WorkflowProgressPanel'
import {
  buildCentralAgentState,
  buildEdgeNodeCards,
  deriveProgressHealth,
  summarizeStageCounters,
  type EdgeNodeStatus,
} from './components/workflow-progress/workflowProgress'
import { ArchivePage } from './pages/ArchivePage'
import { OverviewPage } from './pages/OverviewPage'
import { TheaterPage } from './pages/TheaterPage'
import { WorkspacePage } from './pages/WorkspacePage'
import { clearTaskSession, loadTaskSession, saveTaskSession } from './lib/taskSession'
import { buildNetworkPosture } from './lib/network-posture'
import { buildConsoleViewModel, buildOverviewViewModel, type AppState } from './lib/view-models'
import type {
  ActiveTaskSummary,
  CaseDetail,
  CaseSummary,
  CorrectionRecord,
  DemoSample,
  DetectionResult,
  EdgeReportHistoryItem,
  EdgeLatestReport,
  EdgeSummary,
  NetworkAnalysisResult,
  ObservabilitySummary,
  PipelineStage,
  SampleSource,
  TaskStatus,
} from './types/api'

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

const KNOWN_STAGES = new Set<PipelineStage>([
  'pending',
  'packet_intake',
  'flow_sketch',
  'flow_reconstruction',
  'svm_prefilter',
  'windowed_reassembly',
  'deep_analysis',
  'archive_report',
  'completed',
  'failed',
])

function normalizeStage(stage: string | null | undefined): PipelineStage {
  if (!stage) return 'pending'
  return KNOWN_STAGES.has(stage as PipelineStage) ? (stage as PipelineStage) : 'pending'
}

function nowIso(): string {
  return new Date().toISOString()
}

function deriveWorkspaceAppState(taskStatus: string, lastProgressAt: string | null): AppState {
  if (taskStatus === 'failed') return 'failed'
  if (taskStatus === 'completed') return 'completed'

  if (
    taskStatus === 'stalled' ||
    (taskStatus === 'active' &&
      deriveProgressHealth({
        taskStatus,
        lastProgressAt,
        now: nowIso(),
      }) === 'stalled')
  ) {
    return 'stalled'
  }

  if (taskStatus === 'pending' || taskStatus === 'active') {
    return 'processing'
  }

  return 'unknown'
}

const TASK_TOPOLOGY_STORAGE_KEY = 'workspace-progress.task-topology'

function loadTaskTopologyMap(): Record<string, { targetEdgeIds: string[]; liveEdgeId: string | null }> {
  if (typeof window === 'undefined') {
    return {}
  }

  try {
    const raw = window.localStorage.getItem(TASK_TOPOLOGY_STORAGE_KEY)
    if (!raw) {
      return {}
    }

    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') {
      return {}
    }

    return Object.fromEntries(
      Object.entries(parsed).flatMap(([taskId, value]) => {
        if (!value || typeof value !== 'object') {
          return []
        }

        const candidate = value as { targetEdgeIds?: unknown; liveEdgeId?: unknown }
        if (!Array.isArray(candidate.targetEdgeIds)) {
          return []
        }

        const targetEdgeIds = candidate.targetEdgeIds.filter(
          (edgeId): edgeId is string => typeof edgeId === 'string',
        )
        const liveEdgeId = typeof candidate.liveEdgeId === 'string' ? candidate.liveEdgeId : null

        return [[taskId, { targetEdgeIds, liveEdgeId }]]
      }),
    )
  } catch {
    return {}
  }
}

function saveTaskTopologyMap(
  topologyById: Record<string, { targetEdgeIds: string[]; liveEdgeId: string | null }>,
) {
  if (typeof window === 'undefined') {
    return
  }

  try {
    window.localStorage.setItem(TASK_TOPOLOGY_STORAGE_KEY, JSON.stringify(topologyById))
  } catch {
    // Ignore storage failures and keep in-memory behavior.
  }
}

function formatStageCounterPreview(stageCounters: Record<string, number>): string | null {
  const completed = stageCounters.completed ?? stageCounters.processed ?? stageCounters.windows_completed
  const total = stageCounters.total ?? stageCounters.total_windows ?? stageCounters.total_packets
  if (typeof completed === 'number' && typeof total === 'number' && total > 0) {
    return `${completed} / ${total}`
  }

  if ('queued' in stageCounters || 'inflight' in stageCounters || 'completed' in stageCounters) {
    return `${stageCounters.queued ?? 0} queued / ${stageCounters.inflight ?? 0} inflight / ${stageCounters.completed ?? 0} completed`
  }

  const entries = Object.entries(stageCounters).slice(0, 2)
  if (entries.length === 0) {
    return null
  }

  return entries.map(([key, value]) => `${key}: ${value}`).join(' / ')
}

const STAGE_COPY: Record<PipelineStage, { label: string; detail: string }> = {
  pending: {
    label: '待命队列',
    detail: '等待接收新的流量样本与任务上下文。',
  },
  packet_intake: {
    label: '报文接入',
    detail: '接收样本并推进仿真态流式回放。',
  },
  flow_sketch: {
    label: '流草图',
    detail: '归并轻量流统计，为粗筛建立工作单位。',
  },
  flow_reconstruction: {
    label: '流重建',
    detail: '聚合报文时序与五元组上下文，形成可分析流。',
  },
  svm_prefilter: {
    label: 'SVM 初筛',
    detail: '快速过滤大部分正常流量，压低后续推理成本。',
  },
  windowed_reassembly: {
    label: '窗口重组',
    detail: '将粗筛命中的流量封装为混合窗口分析单元。',
  },
  deep_analysis: {
    label: '深度分析',
    detail: '对可疑窗口执行语义分析与标签判定。',
  },
  archive_report: {
    label: '结果归档',
    detail: '汇总结果、归档证据，并同步中心状态。',
  },
  completed: {
    label: '结果归档',
    detail: '检测完成，异常档案和压降摘要已生成。',
  },
  failed: {
    label: '流程中断',
    detail: '本次任务未能完成，需要重新提交样本。',
  },
}

const PAGE_COPY: Record<AppSection, { eyebrow: string; title: string; detail: string }> = {
  theater: {
    eyebrow: 'Operations Surface',
    title: '协同态势',
    detail: '汇聚边缘节点、中心研判与协同事件，形成实时运行视图。',
  },
  overview: {
    eyebrow: 'Platform Overview',
    title: '系统总览',
    detail: '查看平台运行状态、边缘节点态势、全网综合研判和最近任务摘要。',
  },
  workspace: {
    eyebrow: 'Detection Workspace',
    title: '检测工作台',
    detail: '提交样本、切换演示源、跟踪检测链路，并观察本次任务结果快照。',
  },
  archive: {
    eyebrow: 'Threat Archive',
    title: '威胁归档',
    detail: '阅读历史报告、查看威胁证据，并完成案件复核。',
  },
}

function mergeReportHistory(
  latestReport: EdgeLatestReport | null,
  historyReports: EdgeReportHistoryItem[],
): EdgeReportHistoryItem[] {
  const reportMap = new Map<string, EdgeReportHistoryItem>()

  if (latestReport) {
    reportMap.set(latestReport.report_id, latestReport)
  }

  for (const report of historyReports) {
    reportMap.set(report.report_id, report)
  }

  return Array.from(reportMap.values()).sort(
    (left, right) => new Date(right.generated_at).getTime() - new Date(left.generated_at).getTime(),
  )
}

function buildResultHeadline(result: DetectionResult): string {
  const incidentHeadline = result.incidents?.[0]?.headline
  if (incidentHeadline) {
    return incidentHeadline
  }

  const threatCount = result.statistics.anomaly_flows_detected
  return threatCount === 0 ? '本次任务未检测到异常' : `检出 ${threatCount} 条异常威胁`
}

function buildResultRiskLevel(result: DetectionResult): string {
  const incidentRiskLevel = result.incidents?.[0]?.risk_level
  if (incidentRiskLevel) {
    return incidentRiskLevel
  }

  const threatCount = result.statistics.anomaly_flows_detected
  if (threatCount >= 5) return 'high'
  if (threatCount > 0) return 'medium'
  return 'low'
}

function buildCurrentTaskArchiveReport(
  result: DetectionResult | null,
  selectedEdgeId: string | null,
  historyReports: EdgeReportHistoryItem[],
): EdgeLatestReport | null {
  if (!result) {
    return null
  }

  const matchedHistoryReport = historyReports.find(
    (report) => report.report.meta.task_id === result.meta.task_id,
  )
  if (matchedHistoryReport) {
    return matchedHistoryReport
  }

  return {
    edge_id: selectedEdgeId ?? historyReports[0]?.edge_id ?? 'edge1',
    report_id: result.meta.task_id,
    generated_at: result.meta.timestamp,
    summary: {
      headline: buildResultHeadline(result),
      risk_level: buildResultRiskLevel(result),
      threat_count: result.statistics.anomaly_flows_detected,
      bandwidth_saved_percent: result.metrics.bandwidth_saved_percent,
    },
    report: result,
  }
}

export function getValidSelectedEdgeId(
  currentSelected: string | null,
  edgeItems: EdgeSummary[],
): string | null {
  if (currentSelected && edgeItems.some((edge) => edge.edge_id === currentSelected)) {
    return currentSelected
  }

  return edgeItems[0]?.edge_id ?? null
}

export default function App() {
  const [taskTopologyById, setTaskTopologyById] = useState<
    Record<string, { targetEdgeIds: string[]; liveEdgeId: string | null }>
  >(() => loadTaskTopologyMap())
  const [section, setSection] = useState<AppSection>('theater')
  const [sampleSource, setSampleSource] = useState<SampleSource>('upload')
  const [appState, setAppState] = useState<AppState>('idle')
  const [taskId, setTaskId] = useState<string | null>(null)
  const [taskFilename, setTaskFilename] = useState<string | null>(null)
  const [taskStatus, setTaskStatus] = useState<string>('pending')
  const [stage, setStage] = useState<PipelineStage>('pending')
  const [progress, setProgress] = useState(0)
  const [stageProgress, setStageProgress] = useState(0)
  const [stageCounters, setStageCounters] = useState<Record<string, number>>({})
  const [message, setMessage] = useState('')
  const [result, setResult] = useState<DetectionResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [demoSamples, setDemoSamples] = useState<DemoSample[]>([])
  const [demoSamplesLoaded, setDemoSamplesLoaded] = useState(false)
  const [demoSamplesLoading, setDemoSamplesLoading] = useState(false)
  const [demoSamplesError, setDemoSamplesError] = useState<string | null>(null)
  const [selectedDemoSampleId, setSelectedDemoSampleId] = useState<string | null>(null)
  const [demoSamplesRequestKey, setDemoSamplesRequestKey] = useState(0)
  const [sampleAssignmentsByEdge, setSampleAssignmentsByEdge] = useState<Record<string, string | null>>({})
  const [assignmentBusyEdgeIds, setAssignmentBusyEdgeIds] = useState<string[]>([])
  const [edges, setEdges] = useState<EdgeSummary[]>([])
  const [edgesLoading, setEdgesLoading] = useState(true)
  const [edgesError, setEdgesError] = useState<string | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  const [selectedEdgeReport, setSelectedEdgeReport] = useState<EdgeLatestReport | null>(null)
  const [selectedEdgeReportId, setSelectedEdgeReportId] = useState<string | null>(null)
  const [archiveManualSelectionId, setArchiveManualSelectionId] = useState<string | null>(null)
  const [edgeReports, setEdgeReports] = useState<EdgeReportHistoryItem[]>([])
  const [edgeReportLoading, setEdgeReportLoading] = useState(false)
  const [edgeReportError, setEdgeReportError] = useState<string | null>(null)
  const [edgeReportsLoading, setEdgeReportsLoading] = useState(false)
  const [edgeReportsError, setEdgeReportsError] = useState<string | null>(null)
  const [edgeAnalyzeBusy, setEdgeAnalyzeBusy] = useState(false)
  const [broadcastEnabled, setBroadcastEnabled] = useState(false)
  const [networkPostureReports, setNetworkPostureReports] = useState<Record<string, EdgeLatestReport | null>>({})
  const [networkPostureLoading, setNetworkPostureLoading] = useState(false)
  const [networkPostureError, setNetworkPostureError] = useState<string | null>(null)
  const [networkAnalysis, setNetworkAnalysis] = useState<NetworkAnalysisResult | null>(null)
  const [networkAnalyzeBusy, setNetworkAnalyzeBusy] = useState(false)
  const [networkAnalysisError, setNetworkAnalysisError] = useState<string | null>(null)
  const [observabilitySummary, setObservabilitySummary] = useState<ObservabilitySummary | null>(null)
  const [observabilityLoading, setObservabilityLoading] = useState(true)
  const [observabilityError, setObservabilityError] = useState<string | null>(null)
  const [cases, setCases] = useState<CaseSummary[]>([])
  const [casesLoading, setCasesLoading] = useState(true)
  const [casesError, setCasesError] = useState<string | null>(null)
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null)
  const [selectedCase, setSelectedCase] = useState<CaseDetail | null>(null)
  const [selectedCaseSnapshot, setSelectedCaseSnapshot] = useState<CaseDetail | null>(null)
  const [caseDetailLoading, setCaseDetailLoading] = useState(false)
  const [caseDetailError, setCaseDetailError] = useState<string | null>(null)
  const [caseReviewBusy, setCaseReviewBusy] = useState(false)
  const [humanReviewBusy, setHumanReviewBusy] = useState(false)
  const [humanReviewQueue, setHumanReviewQueue] = useState<CaseSummary[]>([])
  const [corrections, setCorrections] = useState<CorrectionRecord[]>([])
  const [caseEdgeFilter, setCaseEdgeFilter] = useState<string>('all')
  const [networkScope, setNetworkScope] = useState<'all' | 'selected'>('all')
  const [activeTasks, setActiveTasks] = useState<ActiveTaskSummary[]>([])
  const [lastProgressAt, setLastProgressAt] = useState<string | null>(null)
  const [awaitingRecoveredHeartbeat, setAwaitingRecoveredHeartbeat] = useState(false)
  const pollTimeoutRef = useRef<number | null>(null)
  const activeTaskRef = useRef<string | null>(null)
  const requestVersionRef = useRef(0)
  const activeRequestControllersRef = useRef(new Set<AbortController>())

  const createRequestController = useCallback(() => {
    const controller = new AbortController()
    activeRequestControllersRef.current.add(controller)
    return controller
  }, [])

  const releaseRequestController = useCallback((controller: AbortController) => {
    activeRequestControllersRef.current.delete(controller)
  }, [])

  const abortActiveRequests = useCallback(() => {
    for (const controller of activeRequestControllersRef.current) {
      controller.abort()
    }
    activeRequestControllersRef.current.clear()
  }, [])

  const clearPolling = useCallback(() => {
    if (pollTimeoutRef.current !== null) {
      window.clearTimeout(pollTimeoutRef.current)
      pollTimeoutRef.current = null
    }
    activeTaskRef.current = null
  }, [])

  const rememberTaskSession = useCallback(
    (nextTaskId: string, lastSeenStatus: string, isUserPinned: boolean = false) => {
      saveTaskSession({
        taskId: nextTaskId,
        lastSeenStatus,
        selectedAt: nowIso(),
        isUserPinned,
      })
    },
    [],
  )

  const rememberTaskTopology = useCallback(
    (nextTaskId: string, topology: { targetEdgeIds: string[]; liveEdgeId: string | null }) => {
      setTaskTopologyById((current) => ({
        ...current,
        [nextTaskId]: {
          targetEdgeIds: Array.from(new Set(topology.targetEdgeIds)),
          liveEdgeId: topology.liveEdgeId,
        },
      }))
    },
    [],
  )

  const clearTaskRuntimeView = useCallback(() => {
    setTaskFilename(null)
    setTaskStatus('pending')
    setStage('pending')
    setProgress(0)
    setStageProgress(0)
    setStageCounters({})
    setLastProgressAt(null)
    setMessage('')
    setResult(null)
    setSelectedEdgeReportId(null)
    setArchiveManualSelectionId(null)
    setError(null)
    setAwaitingRecoveredHeartbeat(false)
  }, [])

  const syncActiveTask = useCallback((summary: ActiveTaskSummary) => {
    setActiveTasks((currentTasks) => {
      const nextTasks = currentTasks.filter((task) => task.task_id !== summary.task_id)
      if (!summary.recoverable) {
        return nextTasks
      }
      nextTasks.unshift(summary)
      return nextTasks
    })
  }, [])

  const invalidateRequests = useCallback(() => {
    requestVersionRef.current += 1
    clearPolling()
    abortActiveRequests()
    setDemoSamplesLoading(false)
  }, [abortActiveRequests, clearPolling])

  const pollStatus = useCallback(
    async (nextTaskId: string, requestVersion: number, filenameHint: string | null = null) => {
      activeTaskRef.current = nextTaskId
      let consecutiveErrors = 0

      const poll = async (): Promise<boolean> => {
        if (activeTaskRef.current !== nextTaskId || requestVersionRef.current !== requestVersion) {
          return true
        }

        const statusController = createRequestController()
        try {
          const status: TaskStatus = await getTaskStatus(nextTaskId, statusController.signal)
          consecutiveErrors = 0

          if (activeTaskRef.current !== nextTaskId || requestVersionRef.current !== requestVersion) {
            return true
          }

          const normalizedStage = normalizeStage(status.stage)
          const nextLastProgressAt = status.last_progress_at ?? null

          setTaskStatus(status.status)
          setStage(normalizedStage)
          setProgress(status.overall_progress ?? status.progress)
          setStageProgress(status.stage_progress ?? status.progress)
          setStageCounters(status.stage_counters ?? {})
          setMessage(status.message)
          setLastProgressAt(nextLastProgressAt)
          setAwaitingRecoveredHeartbeat((current) => (
            current &&
            !nextLastProgressAt &&
            (status.status === 'active' || status.status === 'stalled')
          ))
          rememberTaskSession(nextTaskId, status.status, loadTaskSession()?.isUserPinned ?? false)
          syncActiveTask({
            task_id: nextTaskId,
            status: status.status,
            stage: normalizedStage,
            overall_progress: status.overall_progress ?? status.progress,
            stage_progress: status.stage_progress ?? status.progress,
            filename: filenameHint ?? '',
            last_progress_at: nextLastProgressAt,
            updated_at: status.updated_at ?? nowIso(),
            recoverable: status.recoverable ?? ['pending', 'active', 'stalled'].includes(status.status),
          })

          if (status.status === 'completed' || status.stage === 'completed') {
            const resultController = createRequestController()
            let resultData

            try {
              resultData = await getTaskResult(nextTaskId, resultController.signal)
            } finally {
              releaseRequestController(resultController)
            }

            if (
              activeTaskRef.current !== nextTaskId ||
              requestVersionRef.current !== requestVersion
            ) {
              return true
            }

            setResult(resultData)
            setSelectedEdgeReportId(resultData.meta.task_id)
            setAppState('completed')
            rememberTaskSession(nextTaskId, 'completed', loadTaskSession()?.isUserPinned ?? false)
            clearPolling()
            return true
          }

          if (status.status === 'failed' || status.stage === 'failed') {
            setAppState('failed')
            setError(status.message)
            rememberTaskSession(nextTaskId, 'failed', loadTaskSession()?.isUserPinned ?? false)
            clearPolling()
            return true
          }

          setAppState(deriveWorkspaceAppState(status.status, nextLastProgressAt))

          return false
        } catch (pollError) {
          if (isAbortError(pollError)) {
            return true
          }
          if (activeTaskRef.current !== nextTaskId || requestVersionRef.current !== requestVersion) {
            return true
          }

          consecutiveErrors += 1
          if (consecutiveErrors >= 3) {
            setAppState('stalled')
            setError(null)
            setMessage('状态同步中断，正在重连')
            return false
          }

          return false
        } finally {
          releaseRequestController(statusController)
        }
      }

      const loop = async () => {
        const done = await poll()
        if (!done && activeTaskRef.current === nextTaskId && requestVersionRef.current === requestVersion) {
          pollTimeoutRef.current = window.setTimeout(loop, 1000)
        }
      }

      await loop()
    },
    [clearPolling, rememberTaskSession, syncActiveTask],
  )

  const handleUpload = useCallback(
    async (file: File): Promise<boolean> => {
      invalidateRequests()
      const requestVersion = requestVersionRef.current

      setSection('workspace')
      setAppState('uploading')
      setTaskId(null)
      clearTaskRuntimeView()
      setTaskFilename(file.name)
      setMessage('样本已接收，正在创建检测任务。')
      const uploadLiveEdgeId = getValidSelectedEdgeId(selectedEdgeId, edges)

      const uploadController = createRequestController()
      try {
        const response = await uploadPcap(file, uploadController.signal)
        releaseRequestController(uploadController)
        if (requestVersionRef.current !== requestVersion) return false

        setTaskId(response.task_id)
        rememberTaskTopology(response.task_id, {
          targetEdgeIds: uploadLiveEdgeId ? [uploadLiveEdgeId] : [],
          liveEdgeId: uploadLiveEdgeId,
        })
        rememberTaskSession(response.task_id, 'pending')
        syncActiveTask({
          task_id: response.task_id,
          status: 'pending',
          stage: 'pending',
          overall_progress: 0,
          stage_progress: 0,
          filename: file.name,
          last_progress_at: null,
          updated_at: nowIso(),
          recoverable: true,
        })
        setAppState('processing')
        setMessage(response.message || '任务已创建，等待进入流水线。')
        await pollStatus(response.task_id, requestVersion, file.name)
        return requestVersionRef.current === requestVersion
      } catch (uploadError) {
        releaseRequestController(uploadController)
        if (isAbortError(uploadError)) {
          return false
        }
        if (requestVersionRef.current !== requestVersion) return false

        setAppState('failed')
        setError(uploadError instanceof Error ? uploadError.message : '样本上传失败')
        setMessage('样本上传未完成，请检查后端服务或重新尝试。')
        return false
      }
    },
    [clearTaskRuntimeView, edges, invalidateRequests, pollStatus, rememberTaskSession, rememberTaskTopology, selectedEdgeId, syncActiveTask],
  )

  const handleDemoStart = useCallback(
    async (sampleId: string): Promise<boolean> => {
      invalidateRequests()
      const requestVersion = requestVersionRef.current

      setSection('workspace')
      setSampleSource('demo')
      setAppState('processing')
      setTaskId(null)
      clearTaskRuntimeView()
      const selectedSample = demoSamples.find((sample) => sample.id === sampleId) ?? null
      setTaskFilename(selectedSample?.filename ?? sampleId)
      setMessage('演示样本已选择，正在创建检测任务。')

      const targetEdgeId = getValidSelectedEdgeId(selectedEdgeId, edges)
      if (!targetEdgeId) {
        setAppState('failed')
        setError('当前无可用 edge，无法启动演示检测')
        setMessage('当前无可用 edge，无法启动演示检测。')
        return false
      }
      const broadcastEdgeIds = broadcastEnabled ? edges.map((edge) => edge.edge_id) : []
      const targetEdgeIds = broadcastEnabled ? broadcastEdgeIds : [targetEdgeId]

      const demoController = createRequestController()
      try {
        const response = await startDemoDetection(
          sampleId,
          targetEdgeId,
          broadcastEnabled,
          broadcastEdgeIds,
          demoController.signal,
        )
        releaseRequestController(demoController)
        if (requestVersionRef.current !== requestVersion) return false

        setTaskId(response.task_id)
        rememberTaskTopology(response.task_id, {
          targetEdgeIds,
          liveEdgeId: targetEdgeId,
        })
        rememberTaskSession(response.task_id, 'pending')
        syncActiveTask({
          task_id: response.task_id,
          status: 'pending',
          stage: 'pending',
          overall_progress: 0,
          stage_progress: 0,
          filename: selectedSample?.filename ?? sampleId,
          last_progress_at: null,
          updated_at: nowIso(),
          recoverable: true,
        })
        setMessage(response.message || '演示任务已创建，等待进入流水线。')
        await pollStatus(response.task_id, requestVersion, selectedSample?.filename ?? sampleId)
        return requestVersionRef.current === requestVersion
      } catch (demoError) {
        releaseRequestController(demoController)
        if (isAbortError(demoError)) {
          return false
        }
        if (requestVersionRef.current !== requestVersion) return false

        setAppState('failed')
        setError(demoError instanceof Error ? demoError.message : '演示样本检测失败')
        setMessage('演示任务未能启动，请检查后端服务或重新尝试。')
        return false
      }
    },
    [broadcastEnabled, clearTaskRuntimeView, demoSamples, edges, invalidateRequests, pollStatus, rememberTaskSession, rememberTaskTopology, selectedEdgeId, syncActiveTask],
  )

  const handleAssignSampleToEdge = useCallback((edgeId: string, sampleId: string | null) => {
    setSampleAssignmentsByEdge((current) => ({
      ...current,
      [edgeId]: sampleId,
    }))
  }, [])

  const handleAssignSampleToAllEdges = useCallback((sampleId: string) => {
    setSampleAssignmentsByEdge((current) => {
      const next = { ...current }
      for (const edge of edges) {
        next[edge.edge_id] = sampleId
      }
      return next
    })
  }, [edges])

  const handleAssignedDemoStart = useCallback(async () => {
    const assignedRows = edges
      .map((edge) => ({
        edgeId: edge.edge_id,
        sampleId: sampleAssignmentsByEdge[edge.edge_id] ?? null,
        sample: demoSamples.find((item) => item.id === sampleAssignmentsByEdge[edge.edge_id]) ?? null,
      }))
      .filter((row): row is { edgeId: string; sampleId: string; sample: DemoSample } => (
        !!row.sampleId && !!row.sample
      ))

    if (assignedRows.length === 0) {
      setError('请至少为一个 edge 分配演示样本')
      setMessage('请先完成 edge 样本分配。')
      return
    }

    invalidateRequests()
    const requestVersion = requestVersionRef.current
    setSection('workspace')
    setSampleSource('demo')
    setAppState('processing')
    setTaskId(null)
    clearTaskRuntimeView()
    setTaskFilename(`${assignedRows.length} edge assigned samples`)
    setMessage('正在按 edge 分发演示检测任务。')
    setAssignmentBusyEdgeIds(assignedRows.map((row) => row.edgeId))

    const startedTaskIds: string[] = []

    try {
      const responses = await Promise.all(
        assignedRows.map(async (row) => {
          const controller = createRequestController()
          try {
            const response = await startDemoDetection(
              row.sampleId,
              row.edgeId,
              false,
              [],
              controller.signal,
            )
            return { row, response }
          } finally {
            releaseRequestController(controller)
          }
        }),
      )

      if (requestVersionRef.current !== requestVersion) return

      for (const { row, response } of responses) {
        startedTaskIds.push(response.task_id)
        rememberTaskTopology(response.task_id, {
          targetEdgeIds: [row.edgeId],
          liveEdgeId: row.edgeId,
        })
        rememberTaskSession(response.task_id, 'pending')
        syncActiveTask({
          task_id: response.task_id,
          status: 'pending',
          stage: 'pending',
          overall_progress: 0,
          stage_progress: 0,
          filename: row.sample.filename,
          last_progress_at: null,
          updated_at: nowIso(),
          recoverable: true,
          edge_id: row.edgeId,
          target_edge_ids: [row.edgeId],
        })
      }

      const primary = responses[0]
      setTaskId(primary.response.task_id)
      setTaskFilename(primary.row.sample.filename)
      setMessage(`已向 ${responses.length} 个 edge 分发检测任务。`)

      // Poll all tasks concurrently, not just the first one
      if (responses.length === 1) {
        await pollStatus(primary.response.task_id, requestVersion, primary.row.sample.filename)
      } else {
        await Promise.all(
          responses.map(({ response, row }) =>
            pollStatus(response.task_id, requestVersion, row.sample.filename),
          ),
        )
      }
    } catch (assignmentError) {
      if (isAbortError(assignmentError)) {
        return
      }
      if (requestVersionRef.current !== requestVersion) return

      setAppState('failed')
      setError(assignmentError instanceof Error ? assignmentError.message : '多 edge 演示检测启动失败')
      setMessage('多 edge 演示任务未能全部启动，请检查后端服务或重新尝试。')
    } finally {
      setAssignmentBusyEdgeIds((current) =>
        current.filter((edgeId) => !assignedRows.some((row) => row.edgeId === edgeId)),
      )
    }
  }, [
    clearTaskRuntimeView,
    createRequestController,
    demoSamples,
    edges,
    invalidateRequests,
    pollStatus,
    releaseRequestController,
    rememberTaskSession,
    rememberTaskTopology,
    sampleAssignmentsByEdge,
    syncActiveTask,
  ])

  const handleReset = useCallback(() => {
    invalidateRequests()
    setTaskId(null)
    setSection('overview')
    setSampleSource('upload')
    setAppState('idle')
    clearTaskRuntimeView()
    setDemoSamples([])
    setDemoSamplesLoaded(false)
    setDemoSamplesError(null)
    setSelectedDemoSampleId(null)
    setDemoSamplesRequestKey(0)
    setSampleAssignmentsByEdge({})
    setAssignmentBusyEdgeIds([])
    clearTaskSession()
    setActiveTasks([])
  }, [clearTaskRuntimeView, invalidateRequests])

  useEffect(() => {
    const requestVersion = requestVersionRef.current
    const recoveryController = createRequestController()

    void getActiveTasks(recoveryController.signal)
      .then((items) => {
        releaseRequestController(recoveryController)
        setActiveTasks(items.filter((item) => item.recoverable))
        const session = loadTaskSession()
        const pinnedTask =
          session?.isUserPinned
            ? items.find((item) => item.task_id === session.taskId && item.recoverable)
            : null
        const lastSelectedTask = session
          ? items.find((item) => item.task_id === session.taskId && item.recoverable)
          : null
        const selectedTask = pinnedTask ?? lastSelectedTask ?? items[0] ?? null

        if (!selectedTask) {
          return
        }

        clearTaskRuntimeView()
        setTaskId(selectedTask.task_id)
        setTaskFilename(selectedTask.filename)
        setTaskStatus(selectedTask.status)
        setStage(normalizeStage(selectedTask.stage))
        setProgress(selectedTask.overall_progress)
        setStageProgress(selectedTask.stage_progress ?? selectedTask.overall_progress)
        setLastProgressAt(selectedTask.last_progress_at ?? null)
        setAwaitingRecoveredHeartbeat(
          !selectedTask.last_progress_at &&
            (selectedTask.status === 'active' || selectedTask.status === 'stalled'),
        )
        setMessage('正在恢复进行中的任务状态')
        setSection('workspace')
        setAppState(deriveWorkspaceAppState(selectedTask.status, selectedTask.last_progress_at ?? null))
        rememberTaskSession(
          selectedTask.task_id,
          selectedTask.status,
          session?.isUserPinned ?? false,
        )
        void pollStatus(selectedTask.task_id, requestVersion, selectedTask.filename)
      })
      .catch((loadError) => {
        releaseRequestController(recoveryController)
        if (!isAbortError(loadError)) {
          setActiveTasks([])
        }
      })

    return () => {
      recoveryController.abort()
    }
  }, [clearTaskRuntimeView, createRequestController, pollStatus, releaseRequestController, rememberTaskSession])

  const handleSelectActiveTask = useCallback(
    (nextTaskId: string) => {
      const selectedTask = activeTasks.find((task) => task.task_id === nextTaskId)
      if (!selectedTask || !selectedTask.recoverable) {
        return
      }

      invalidateRequests()
      const requestVersion = requestVersionRef.current
      setSection('workspace')
      clearTaskRuntimeView()
      setTaskId(selectedTask.task_id)
      setTaskFilename(selectedTask.filename)
      setTaskStatus(selectedTask.status)
      setStage(normalizeStage(selectedTask.stage))
      setProgress(selectedTask.overall_progress)
      setStageProgress(selectedTask.stage_progress ?? selectedTask.overall_progress)
      setLastProgressAt(selectedTask.last_progress_at ?? null)
      setAwaitingRecoveredHeartbeat(
        !selectedTask.last_progress_at &&
          (selectedTask.status === 'active' || selectedTask.status === 'stalled'),
      )
      setMessage('正在切换接管任务')
      setAppState(deriveWorkspaceAppState(selectedTask.status, selectedTask.last_progress_at ?? null))
      rememberTaskSession(selectedTask.task_id, selectedTask.status, true)
      void pollStatus(selectedTask.task_id, requestVersion, selectedTask.filename)
    },
    [activeTasks, clearTaskRuntimeView, invalidateRequests, pollStatus, rememberTaskSession],
  )

  useEffect(() => {
    saveTaskTopologyMap(taskTopologyById)
  }, [taskTopologyById])

  useEffect(() => {
    let cancelled = false

    void getEdges()
      .then((edgeItems) => {
        if (cancelled) return
        setEdges(edgeItems)
        setSelectedEdgeId((currentSelected) => getValidSelectedEdgeId(currentSelected, edgeItems))
        setEdgesError(null)
      })
      .catch((loadError) => {
        if (cancelled) return
        setEdges([])
        setSelectedEdgeId(null)
        setEdgesError(loadError instanceof Error ? loadError.message : 'Edge 列表加载失败')
      })
      .finally(() => {
        if (cancelled) return
        setEdgesLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    setSelectedEdgeId((currentSelected) => getValidSelectedEdgeId(currentSelected, edges))
  }, [edges])

  useEffect(() => {
    let cancelled = false

    setObservabilityLoading(true)
    setObservabilityError(null)

    void getObservabilitySummary()
      .then((summary) => {
        if (cancelled) return
        setObservabilitySummary(summary)
      })
      .catch((loadError) => {
        if (cancelled) return
        setObservabilitySummary(null)
        setObservabilityError(
          loadError instanceof Error ? loadError.message : '观测摘要加载失败',
        )
      })
      .finally(() => {
        if (!cancelled) {
          setObservabilityLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    void Promise.allSettled([
      getCases(),
      getCases({ status: 'needs_human_review' }),
      getCorrections(),
    ])
      .then(([casesResult, humanReviewQueueResult, correctionsResult]) => {
        if (cancelled) return

        if (casesResult.status === 'fulfilled') {
          setCases(casesResult.value)
          setSelectedCaseId((currentSelected) => {
            if (
              currentSelected &&
              casesResult.value.some((caseItem) => caseItem.case_id === currentSelected)
            ) {
              return currentSelected
            }
            return casesResult.value[0]?.case_id ?? null
          })
          setCasesError(null)
        } else {
          setCases([])
          setSelectedCaseId(null)
          setCasesError(
            casesResult.reason instanceof Error
              ? casesResult.reason.message
              : 'Case 列表加载失败',
          )
        }

        if (humanReviewQueueResult.status === 'fulfilled') {
          setHumanReviewQueue(humanReviewQueueResult.value)
        } else {
          setHumanReviewQueue([])
        }

        if (correctionsResult.status === 'fulfilled') {
          setCorrections(correctionsResult.value)
        } else {
          setCorrections([])
        }
      })
      .finally(() => {
        if (!cancelled) {
          setCasesLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!selectedEdgeId) {
      setSelectedEdgeReport(null)
      setSelectedEdgeReportId(null)
      setArchiveManualSelectionId(null)
      setEdgeReports([])
      return
    }

    let cancelled = false

    setEdgeReportLoading(true)
    setEdgeReportError(null)
    setEdgeReportsLoading(true)
    setEdgeReportsError(null)
    setSelectedEdgeReport(null)
    setSelectedEdgeReportId(null)
    setArchiveManualSelectionId(null)
    setEdgeReports([])

    void Promise.allSettled([
      getLatestEdgeReport(selectedEdgeId),
      getEdgeReports(selectedEdgeId),
    ])
      .then(([latestResult, historyResult]) => {
        if (cancelled) return

        const latestReport =
          latestResult.status === 'fulfilled' ? latestResult.value : null
        const historyReports =
          historyResult.status === 'fulfilled' ? historyResult.value : []
        const mergedReports = mergeReportHistory(latestReport, historyReports)
        const displayedReport = latestReport ?? mergedReports[0] ?? null

        if (latestResult.status === 'rejected') {
          setEdgeReportError(
            latestResult.reason instanceof Error
              ? latestResult.reason.message
              : '最新情报加载失败',
          )
        } else {
          setEdgeReportError(null)
        }

        if (historyResult.status === 'rejected') {
          setEdgeReportsError(
            historyResult.reason instanceof Error
              ? historyResult.reason.message
              : '历史报告加载失败',
          )
        } else {
          setEdgeReportsError(null)
        }

        setEdgeReports(mergedReports)
        setSelectedEdgeReport(displayedReport)
        setSelectedEdgeReportId(displayedReport?.report_id ?? null)
      })
      .finally(() => {
        if (!cancelled) {
          setEdgeReportLoading(false)
          setEdgeReportsLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [selectedEdgeId])

  // 全网态势：任务完成后（或 edge 清单变化时）并发拉取每个 edge 的最新报告，
  // 聚合成全网态势总览。单 edge 失败不阻断其它展示（allSettled 容错）。
  useEffect(() => {
    if (edges.length === 0) {
      setNetworkPostureReports({})
      return
    }
    let cancelled = false
    const requestVersion = requestVersionRef.current
    setNetworkPostureLoading(true)
    setNetworkPostureError(null)

    void Promise.allSettled(
      edges.map((edge) => {
        const controller = createRequestController()
        try {
          return getLatestEdgeReport(edge.edge_id).then(
            (report) => {
              releaseRequestController(controller)
              return { edgeId: edge.edge_id, report }
            },
            (loadError: unknown) => {
              releaseRequestController(controller)
              return {
                edgeId: edge.edge_id,
                report: null,
                error: loadError instanceof Error ? loadError.message : 'edge 报告加载失败',
              }
            },
          )
        } catch (err) {
          releaseRequestController(controller)
          return Promise.resolve({ edgeId: edge.edge_id, report: null, error: String(err) })
        }
      }),
    ).then((results) => {
      if (cancelled || requestVersionRef.current !== requestVersion) return
      const next: Record<string, EdgeLatestReport | null> = {}
      let firstError: string | null = null
      for (const settled of results) {
        if (settled.status === 'fulfilled') {
          const value = settled.value as {
            edgeId: string
            report: EdgeLatestReport | null
            error?: string
          }
          next[value.edgeId] = value.report
          if (!value.report && value.error && !firstError) {
            firstError = value.error
          }
        }
      }
      setNetworkPostureReports(next)
      setNetworkPostureError(firstError)
      setNetworkPostureLoading(false)
    })

    return () => {
      cancelled = true
    }
  }, [appState, edges, createRequestController, releaseRequestController])

  useEffect(() => {
    if (!selectedCaseId) {
      setSelectedCase(null)
      setSelectedCaseSnapshot(null)
      setCaseDetailError(null)
      return
    }

    let cancelled = false
    setCaseDetailLoading(true)
    setCaseDetailError(null)
    setSelectedCase(null)

    void getCase(selectedCaseId)
      .then((caseDetail) => {
        if (cancelled) return
        setSelectedCase(caseDetail)
        setSelectedCaseSnapshot(caseDetail)
      })
      .catch((loadError) => {
        if (cancelled) return
        setSelectedCase(null)
        setCaseDetailError(loadError instanceof Error ? loadError.message : 'Case 详情加载失败')
      })
      .finally(() => {
        if (!cancelled) {
          setCaseDetailLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [selectedCaseId])

  useEffect(() => {
    if (section !== 'workspace' || sampleSource !== 'demo' || demoSamplesRequestKey === 0) {
      return
    }

    const requestVersion = requestVersionRef.current
    setDemoSamplesLoading(true)
    setDemoSamplesError(null)

    const demoSamplesController = createRequestController()
    void getDemoSamples(demoSamplesController.signal)
      .then((samples) => {
        releaseRequestController(demoSamplesController)
        if (requestVersionRef.current !== requestVersion) return

        setDemoSamples(samples)
        setSelectedDemoSampleId((currentSelected) => {
          if (currentSelected && samples.some((sample) => sample.id === currentSelected)) {
            return currentSelected
          }
          return samples[0]?.id ?? null
        })
        setDemoSamplesLoaded(true)
      })
      .catch((loadError) => {
        releaseRequestController(demoSamplesController)
        if (isAbortError(loadError)) {
          return
        }
        if (requestVersionRef.current !== requestVersion) return

        setDemoSamples([])
        setSelectedDemoSampleId(null)
        setDemoSamplesError(loadError instanceof Error ? loadError.message : '演示样本加载失败')
      })
      .finally(() => {
        if (requestVersionRef.current === requestVersion) {
          setDemoSamplesLoading(false)
        }
      })
  }, [demoSamplesRequestKey, sampleSource, section])

  useEffect(() => {
    return () => {
      invalidateRequests()
    }
  }, [invalidateRequests])

  const handleEdgeAnalyze = useCallback(async () => {
    if (!selectedEdgeId) return

    setEdgeAnalyzeBusy(true)
    setEdgeReportError(null)

    try {
      const report = await startEdgeAnalysis(selectedEdgeId)
      let historyReports: EdgeReportHistoryItem[] = []

      try {
        historyReports = await getEdgeReports(selectedEdgeId)
        setEdgeReportsError(null)
      } catch (historyError) {
        setEdgeReportsError(
          historyError instanceof Error ? historyError.message : '历史报告加载失败',
        )
      }

      const mergedReports = mergeReportHistory(
        report,
        historyReports.length > 0 ? historyReports : edgeReports,
      )

      setSelectedEdgeReport(report)
      setSelectedEdgeReportId(report.report_id)
      setArchiveManualSelectionId(null)
      setEdgeReports(mergedReports)
      setEdges((currentEdges) =>
        currentEdges.map((edge) =>
          edge.edge_id === selectedEdgeId
            ? {
                ...edge,
                threat_count: report.summary.threat_count,
                risk_level: report.summary.risk_level,
                last_reported_at: report.generated_at,
              }
            : edge,
        ),
      )
    } catch (analysisError) {
      setEdgeReportError(analysisError instanceof Error ? analysisError.message : '单 edge 分析失败')
    } finally {
      setEdgeAnalyzeBusy(false)
    }
  }, [edgeReports, selectedEdgeId])

  const handleNetworkAnalyze = useCallback(async () => {
    setNetworkAnalyzeBusy(true)
    setNetworkAnalysisError(null)

    try {
      const edgeIds = networkScope === 'selected' && selectedEdgeId ? [selectedEdgeId] : undefined
      const analysis = await startNetworkAnalysis(edgeIds ? { edge_ids: edgeIds } : {})
      setNetworkAnalysis(analysis)
    } catch (analysisError) {
      setNetworkAnalysisError(
        analysisError instanceof Error ? analysisError.message : '全网综合研判失败',
      )
    } finally {
      setNetworkAnalyzeBusy(false)
    }
  }, [networkScope, selectedEdgeId])

  const handleCaseReviewRefresh = useCallback(async () => {
    if (!selectedCaseId) return

    setCaseReviewBusy(true)
    setCaseDetailError(null)

    try {
      await triggerCaseReview(selectedCaseId)
      const [caseDetail, correctionRows, humanReviewRows] = await Promise.all([
        getCase(selectedCaseId),
        getCorrections(),
        getCases({ status: 'needs_human_review' }),
      ])

      setSelectedCase(caseDetail)
      setSelectedCaseSnapshot(caseDetail)
      setCorrections(correctionRows)
      setHumanReviewQueue(humanReviewRows)
      setCases((currentCases) =>
        currentCases.map((caseItem) =>
          caseItem.case_id === selectedCaseId
            ? {
                ...caseItem,
                status: caseDetail.status,
                updated_at: caseDetail.updated_at,
                final_label: caseDetail.final_label,
                final_confidence: caseDetail.final_confidence,
                resolution_reason: caseDetail.resolution_reason,
              }
            : caseItem,
        ),
      )
    } catch (reviewError) {
      setCaseDetailError(reviewError instanceof Error ? reviewError.message : 'Case 复核失败')
    } finally {
      setCaseReviewBusy(false)
    }
  }, [selectedCaseId])

  const refreshCaseReviewState = useCallback(async (caseId: string) => {
    const [caseRows, humanReviewRows, caseDetail, correctionRows] = await Promise.all([
      getCases(),
      getCases({ status: 'needs_human_review' }),
      getCase(caseId),
      getCorrections(),
    ])
    setCases(caseRows)
    setHumanReviewQueue(humanReviewRows)
    setSelectedCase(caseDetail)
    setSelectedCaseSnapshot(caseDetail)
    setCorrections(correctionRows)
  }, [])

  const handleRequestHumanReview = useCallback(async ({
    caseId,
    reason,
  }: {
    caseId: string
    reason: string
  }) => {
    setHumanReviewBusy(true)
    setCaseDetailError(null)

    try {
      await requestHumanReview(caseId, { reason })
      await refreshCaseReviewState(caseId)
      setSelectedCaseId(caseId)
    } catch (reviewError) {
      setCaseDetailError(
        reviewError instanceof Error ? reviewError.message : '人工复核申请失败',
      )
    } finally {
      setHumanReviewBusy(false)
    }
  }, [refreshCaseReviewState])

  const handleSubmitHumanReview = useCallback(async ({
    caseId,
    finalLabel,
    reason,
    notes,
  }: {
    caseId: string
    finalLabel: string
    reason: string
    notes: string
  }) => {
    setHumanReviewBusy(true)
    setCaseDetailError(null)

    try {
      await submitHumanReview(caseId, {
        final_label: finalLabel,
        reason,
        notes,
      })
      await refreshCaseReviewState(caseId)
      setSelectedCaseId(caseId)
    } catch (reviewError) {
      setCaseDetailError(
        reviewError instanceof Error ? reviewError.message : '人工复核提交失败',
      )
    } finally {
      setHumanReviewBusy(false)
    }
  }, [refreshCaseReviewState])

  const currentStage = STAGE_COPY[stage] ?? STAGE_COPY.pending
  const currentRuntimeTask =
    taskId
      ? {
          task_id: taskId,
          status: taskStatus,
          stage,
          overall_progress: progress,
          stage_progress: stageProgress,
          filename: taskFilename ?? '',
          last_progress_at: lastProgressAt,
          recoverable: ['pending', 'active', 'stalled'].includes(taskStatus),
        }
      : null
  const consoleViewModel = buildConsoleViewModel({
    appState,
    stage,
    message,
    result,
    error,
  })
  const overviewViewModel = buildOverviewViewModel(result, {
    activeTask: currentRuntimeTask,
    status: taskStatus,
    stage,
    overallProgress: progress,
    stageProgress,
    stageCounters,
  })
  const streamHealth = currentRuntimeTask
    ? [
        { label: '任务状态', value: taskStatus },
        { label: '接管状态', value: currentRuntimeTask.recoverable ? '可恢复' : '已封存' },
        {
          label: '最近进展',
          value: lastProgressAt ?? formatStageCounterPreview(stageCounters) ?? '等待进度心跳',
        },
      ]
    : []
  const uiTopologyFallback = {
    targetEdgeIds:
      broadcastEnabled && edges.length > 1
        ? edges.map((edge) => edge.edge_id)
        : selectedEdgeId
          ? [selectedEdgeId]
          : edges[0]
            ? [edges[0].edge_id]
            : [],
    liveEdgeId: selectedEdgeId ?? edges[0]?.edge_id ?? null,
  }
  const taskTopology = taskId
    ? (taskTopologyById[taskId] ?? uiTopologyFallback)
    : uiTopologyFallback
  const workflowTargetEdgeIds = taskTopology.targetEdgeIds
  const liveEdgeId =
    taskTopology.liveEdgeId ??
    (uiTopologyFallback.liveEdgeId && workflowTargetEdgeIds.includes(uiTopologyFallback.liveEdgeId)
      ? uiTopologyFallback.liveEdgeId
      : workflowTargetEdgeIds[0] ?? null)
  const progressHealth =
    taskId && lastProgressAt
      ? deriveProgressHealth({
          taskStatus,
          lastProgressAt,
          now: nowIso(),
        })
      : null
  const liveEdgeStatus: EdgeNodeStatus =
    taskStatus === 'failed' || stage === 'failed'
      ? 'failed'
      : taskStatus === 'completed' || stage === 'completed'
      ? 'done'
      : !['pending', 'active', 'stalled'].includes(taskStatus)
        ? 'unknown'
      : awaitingRecoveredHeartbeat
        ? 'waiting'
      : !lastProgressAt
        ? 'pending'
      : progressHealth
        ? progressHealth
        : 'pending'
  const stageCardActiveId =
    stage === 'completed' || stage === 'failed'
      ? 'archive_report'
      : stage
  const stageMetrics = summarizeStageCounters(stageCounters)
  const activeStageLabel = stage === 'failed' ? currentStage.label : null
  const activeStageStatus =
    stage === 'failed' || taskStatus === 'failed'
      ? 'failed'
      : awaitingRecoveredHeartbeat
        ? 'stalled'
      : taskStatus === 'stalled' || progressHealth === 'stalled'
        ? 'stalled'
        : null
  const activeStageDetail =
    awaitingRecoveredHeartbeat
      ? '等待心跳恢复，当前任务已恢复，但仍未收到新的运行心跳。'
      : activeStageStatus === 'stalled'
      ? '等待心跳恢复，当前阶段已超过阈值未刷新。'
      : progressHealth === 'slow'
        ? '处理中，等待当前批次完成。'
        : currentStage.detail
  const activeStageProgress = stage === 'failed' ? 0 : stageProgress
  const activeStageMetrics = stage === 'failed' || stage === 'completed' ? [] : stageMetrics
  const stageCards: WorkflowProgressPanelProps['stageCards'] = overviewViewModel.pipeline.map((item) => ({
    id: item.id,
    label: item.id === stageCardActiveId && activeStageLabel ? activeStageLabel : item.label,
    status:
      item.id === stageCardActiveId && activeStageStatus
        ? activeStageStatus
        : item.id === stageCardActiveId && stage === 'failed'
          ? 'failed'
          : item.state,
    progress:
      item.state === 'done'
        ? 100
        : item.id === stageCardActiveId
          ? activeStageProgress
          : 0,
    metrics: item.id === stageCardActiveId ? activeStageMetrics : [],
    detail: item.id === stageCardActiveId ? activeStageDetail : item.detail,
  }))
  const edgeTaskStatus =
    taskStatus === 'active' && liveEdgeStatus === 'stalled'
      ? 'stalled'
      : taskStatus
  const nodeCardsBase = buildEdgeNodeCards({
    targetEdgeIds: workflowTargetEdgeIds,
    liveEdgeId,
    overallProgress: progress,
    stageProgress,
    stageLabel: currentStage.label,
    taskStatus: edgeTaskStatus,
  })
  const centralNodeState = buildCentralAgentState({
    stage,
    centralReporting: result?.meta.central_reporting ?? null,
  })
  const hasPartialEdgeFailure =
    (taskStatus === 'completed' || stage === 'completed') && message.includes('部分 edge 失败')
  const nodeCards: WorkflowProgressPanelProps['nodeCards'] = [
    ...nodeCardsBase.map((card) => {
      if (card.kind !== 'edge') {
        return card
      }

      const nextStatus: EdgeNodeStatus =
        card.label === liveEdgeId
          ? liveEdgeStatus
          : hasPartialEdgeFailure && card.status === 'done'
            ? 'partial'
            : card.status

      return {
        ...card,
        status: nextStatus,
        progressMode:
          card.label === liveEdgeId && awaitingRecoveredHeartbeat
            ? 'status-only'
            : card.progressMode,
        progress:
          card.label === liveEdgeId && awaitingRecoveredHeartbeat
            ? null
            : card.progress,
      }
    }),
    {
      kind: 'central',
      label: 'central-agent',
      statusLabel: centralNodeState.label,
      tone: centralNodeState.tone,
    },
  ]
  const workflowProgress: WorkflowProgressPanelProps = {
    summaryCards: [
      { label: '任务状态', value: consoleViewModel.stateLabel },
      { label: '当前阶段', value: currentStage.label },
      { label: '当前样本', value: taskFilename ?? '等待任务恢复或新提交' },
      { label: '总体进度', value: `${progress}%` },
    ],
    stageCards,
    nodeCards,
  }
  const busy = appState === 'uploading' || appState === 'processing' || appState === 'stalled'
  const controlPlaneStatus = edgesLoading
    ? '控制面加载中'
    : edgesError
      ? '控制面异常'
      : `${edges.length} 个 edge 在线视图`
  const availableEdgeIds = Array.from(new Set(cases.flatMap((caseItem) => caseItem.edge_ids))).sort()
  const pageCopy = PAGE_COPY[section]
  const pageActions =
    section === 'workspace' ? (
      <button type="button" className={styles.secondaryAction} onClick={handleReset}>
        重置当前任务态
      </button>
    ) : null
  const workspaceProps = {
    sampleSource,
    busy,
    sourceActions: {
      onSelectUpload: () => {
        setSampleSource('upload')
      },
      onSelectDemo: () => {
        setSampleSource('demo')
        if (!demoSamplesLoaded || demoSamplesError) {
          setDemoSamplesRequestKey((current) => current + 1)
        }
      },
    },
    upload: {
      onUpload: handleUpload,
    },
    demo: {
      samples: demoSamples,
      selectedSampleId: selectedDemoSampleId,
      isLoading: demoSamplesLoading,
      error: demoSamplesError,
      onSelect: setSelectedDemoSampleId,
      onStart: handleDemoStart,
    },
    broadcast: {
      enabled: broadcastEnabled,
      selectedEdgeId,
      edgeIds: edges.map((edge) => edge.edge_id),
      onToggle: () => {
        setBroadcastEnabled(!broadcastEnabled)
      },
    },
    edgeAssignment: {
      rows: edges.map((edge) => {
        const selectedSampleId = sampleAssignmentsByEdge[edge.edge_id] ?? null
        return {
          edgeId: edge.edge_id,
          displayName: edge.display_name || edge.edge_id,
          selectedSampleId,
          status: selectedSampleId ? 'Ready' : 'Select sample',
        }
      }),
      samples: demoSamples,
      busyEdgeIds: assignmentBusyEdgeIds,
      onAssignSample: handleAssignSampleToEdge,
      onAssignAll: handleAssignSampleToAllEdges,
      onStartAll: handleAssignedDemoStart,
    },
    workspaceRuntime: {
      activeTasks,
      activeTaskId: taskId,
      onSelectTask: handleSelectActiveTask,
    },
    workflowProgress,
    resultSnapshot: {
      result,
    },
    networkPosture: {
      rows: buildNetworkPosture(edges, networkPostureReports),
      loading: networkPostureLoading,
      error: networkPostureError,
    },
  }
  const hasFailedCurrentTask = appState === 'failed' && !!taskId && !result
  const currentTaskArchiveReport = hasFailedCurrentTask
    ? null
    : buildCurrentTaskArchiveReport(result, selectedEdgeId, edgeReports)
  const archiveReportHistory = hasFailedCurrentTask
    ? []
    : mergeReportHistory(currentTaskArchiveReport, edgeReports)
  const preferredArchiveSelectionId =
    (archiveManualSelectionId &&
    archiveReportHistory.some((report) => report.report_id === archiveManualSelectionId)
      ? archiveManualSelectionId
      : currentTaskArchiveReport?.report_id) ?? selectedEdgeReportId
  const archiveSelectedReportId =
    (preferredArchiveSelectionId &&
    archiveReportHistory.some((report) => report.report_id === preferredArchiveSelectionId)
      ? preferredArchiveSelectionId
      : archiveReportHistory[0]?.report_id) ?? null
  const archiveSelectedReport =
    archiveReportHistory.find((report) => report.report_id === archiveSelectedReportId) ?? null
  const archiveResult = archiveSelectedReport?.report ?? null
  const archiveProps = {
    archive: {
      result: archiveResult,
      reportHistory: archiveReportHistory,
      selectedReportId: archiveSelectedReportId,
      reportHistoryLoading: edgeReportsLoading,
      reportHistoryError: edgeReportsError,
      onSelectReport: (reportId: string) => {
        const report = archiveReportHistory.find((item) => item.report_id === reportId)
        if (!report) return
        setSelectedEdgeReport(report)
        setSelectedEdgeReportId(reportId)
        setArchiveManualSelectionId(reportId)
      },
    },
    caseReview: {
      cases,
      selectedCaseId,
      selectedCase,
      selectedCaseSnapshot,
      humanReviewQueue,
      corrections,
      listLoading: casesLoading,
      detailLoading: !!selectedCaseId && caseDetailLoading,
      listError: casesError,
      detailError: caseDetailError,
      reviewBusy: caseReviewBusy,
      humanReviewBusy,
      caseEdgeFilter,
      availableEdgeIds,
      onSelectCase: setSelectedCaseId,
      onRefreshReview: handleCaseReviewRefresh,
      onRequestHumanReview: handleRequestHumanReview,
      onSubmitHumanReview: handleSubmitHumanReview,
      onCaseEdgeFilterChange: (edgeId: string) => {
        setCaseEdgeFilter(edgeId)
        if (edgeId !== 'all') {
          setSelectedEdgeId(edgeId)
        }
      },
    },
  }

  return (
    <div className={styles.shell}>
      <SidebarNav
        activeSection={section}
        onSelectSection={setSection}
        statusLabel={controlPlaneStatus}
      />

      <div className={styles.mainColumn}>
        <PageHeader
          eyebrow={pageCopy.eyebrow}
          title={pageCopy.title}
          detail={pageCopy.detail}
          statusLabel={consoleViewModel.stateLabel}
          statusDetail={
            taskId
              ? error
                ? error
                : `${message || currentStage.detail} · 任务 ${taskId}`
              : error || message || currentStage.detail
          }
          actions={pageActions}
        />

        <main className={styles.content}>
          {section === 'overview' && (
            <OverviewPage
              hero={{
                stateLabel: consoleViewModel.stateLabel,
                stageLabel: currentStage.label,
                stageDetail: error || message || currentStage.detail,
                heroMetrics: consoleViewModel.heroMetrics,
                networkScope,
              }}
              edgeInventory={{
                edges,
                edgesLoading,
                edgesError,
                selectedEdgeId,
                selectedEdgeReport,
                edgeReports,
                edgeReportLoading,
                edgeReportsLoading,
                edgeReportError,
                edgeReportsError,
                edgeAnalyzeBusy,
                onSelectEdge: setSelectedEdgeId,
                onEdgeAnalyze: handleEdgeAnalyze,
              }}
              networkInsight={{
                networkAnalysis,
                networkAnalysisError,
                networkAnalyzeBusy,
                networkScope,
                hasSelectedEdge: !!selectedEdgeId,
                onToggleNetworkScope: () => {
                  setNetworkScope(networkScope === 'all' ? 'selected' : 'all')
                },
                onNetworkAnalyze: handleNetworkAnalyze,
              }}
              observability={{
                summary: observabilitySummary,
                isLoading: observabilityLoading,
                error: observabilityError,
              }}
              recentActivity={{
                activeTask: currentRuntimeTask,
                status: taskStatus,
                stageLabel: currentStage.label,
                stageDetail: currentStage.detail,
                stageProgress,
                overallProgress: progress,
                stageCounters,
                message: error || message || currentStage.detail,
                lastProgressAt,
                streamHealth,
                pipelineItems: overviewViewModel.pipeline,
                selectedEdgeReport,
                edgeReports,
              }}
            />
          )}

          {section === 'theater' && (
            <TheaterPage />
          )}

          {section === 'workspace' && (
            <WorkspacePage {...workspaceProps} />
          )}

          {section === 'archive' && (
            <ArchivePage {...archiveProps} />
          )}
        </main>
      </div>
    </div>
  )
}
