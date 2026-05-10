import type {
  CaseDetail,
  CaseReviewResult,
  CaseSummary,
  CorrectionRecord,
  DemoSample,
  DetectionResponse,
  ActiveTaskSummary,
  EdgeReportHistoryItem,
  DetectionResult,
  EdgeLatestReport,
  EdgeSummary,
  NetworkAnalysisResult,
  NetworkAnalyzeRequest,
  ObservabilitySummary,
  ScenarioDetail,
  ScenarioRun,
  ScenarioSummary,
  TaskStatus,
  HumanReviewRequest,
  HumanReviewResult,
  HumanReviewSubmission,
} from '../types/api'

const API_BASE = '/api'

type RequestSignal = AbortSignal | undefined

type CaseListOptions = {
  status?: string
}

export async function uploadPcap(file: File, signal?: RequestSignal): Promise<DetectionResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/detect`, {
    method: 'POST',
    body: formData,
    signal,
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Upload failed' }))
    throw new Error(error.detail || 'Upload failed')
  }

  return response.json()
}

export async function getTaskStatus(taskId: string, signal?: RequestSignal): Promise<TaskStatus> {
  const response = await fetch(`${API_BASE}/status/${taskId}`, { signal })

  if (!response.ok) {
    throw new Error('Task not found')
  }

  return response.json()
}

export async function getActiveTasks(signal?: RequestSignal): Promise<ActiveTaskSummary[]> {
  const response = signal
    ? await fetch(`${API_BASE}/tasks/active`, { signal })
    : await fetch(`${API_BASE}/tasks/active`)

  if (!response.ok) {
    throw new Error('Active task list unavailable')
  }

  return response.json()
}

export async function getTaskResult(taskId: string, signal?: RequestSignal): Promise<DetectionResult> {
  const response = await fetch(`${API_BASE}/result/${taskId}`, { signal })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Result not found' }))
    throw new Error(error.detail || 'Result not found')
  }

  return response.json()
}

export async function getDemoSamples(signal?: RequestSignal): Promise<DemoSample[]> {
  const response = signal
    ? await fetch(`${API_BASE}/demo-samples`, { signal })
    : await fetch(`${API_BASE}/demo-samples`)

  if (!response.ok) {
    throw new Error('Demo sample list unavailable')
  }

  return response.json()
}

async function readApiError(response: Response, fallback: string): Promise<Error> {
  const error = await response.json().catch(() => ({ detail: fallback }))
  return new Error(error.detail || fallback)
}

export async function getScenarios(signal?: RequestSignal): Promise<ScenarioSummary[]> {
  const response = signal
    ? await fetch(`${API_BASE}/scenarios`, { signal })
    : await fetch(`${API_BASE}/scenarios`)

  if (!response.ok) {
    throw await readApiError(response, 'Scenario list unavailable')
  }

  return response.json()
}

export async function getScenario(
  scenarioId: string,
  signal?: RequestSignal,
): Promise<ScenarioDetail> {
  const response = await fetch(`${API_BASE}/scenarios/${scenarioId}`, signal ? { signal } : undefined)

  if (!response.ok) {
    throw await readApiError(response, 'Scenario detail unavailable')
  }

  return response.json()
}

export async function startScenarioDryRun(
  scenarioId: string,
  signal?: RequestSignal,
): Promise<ScenarioRun> {
  const response = await fetch(`${API_BASE}/scenarios/${scenarioId}/dry-run`, {
    method: 'POST',
    signal,
  })

  if (!response.ok) {
    throw await readApiError(response, 'Scenario dry-run failed')
  }

  return response.json()
}

export async function getScenarioRun(runId: string, signal?: RequestSignal): Promise<ScenarioRun> {
  const response = await fetch(`${API_BASE}/scenarios/runs/${runId}`, signal ? { signal } : undefined)

  if (!response.ok) {
    throw await readApiError(response, 'Scenario run unavailable')
  }

  return response.json()
}

export async function startDemoDetection(
  sampleId: string,
  edgeId: string = 'edge1',
  broadcastEnabled: boolean = false,
  broadcastEdgeIds: string[] = [],
  signal?: RequestSignal,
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
    signal,
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Demo detection failed' }))
    throw new Error(error.detail || 'Demo detection failed')
  }

  return response.json()
}

export async function getEdges(): Promise<EdgeSummary[]> {
  const response = await fetch(`${API_BASE}/edges`)

  if (!response.ok) {
    throw new Error('Edge list unavailable')
  }

  return response.json()
}

export async function getLatestEdgeReport(edgeId: string): Promise<EdgeLatestReport> {
  const response = await fetch(`${API_BASE}/edges/${edgeId}/reports/latest`)

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Edge report unavailable' }))
    throw new Error(error.detail || 'Edge report unavailable')
  }

  return response.json()
}

export async function getEdgeReports(edgeId: string): Promise<EdgeReportHistoryItem[]> {
  const response = await fetch(`${API_BASE}/edges/${edgeId}/reports`)

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Edge reports unavailable' }))
    throw new Error(error.detail || 'Edge reports unavailable')
  }

  return response.json()
}

export async function startEdgeAnalysis(edgeId: string): Promise<EdgeLatestReport> {
  const response = await fetch(`${API_BASE}/edges/${edgeId}/analyze`, {
    method: 'POST',
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Edge analysis failed' }))
    throw new Error(error.detail || 'Edge analysis failed')
  }

  return response.json()
}

export async function startNetworkAnalysis(
  request: NetworkAnalyzeRequest = {},
): Promise<NetworkAnalysisResult> {
  const response = await fetch(`${API_BASE}/network/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Network analysis failed' }))
    throw new Error(error.detail || 'Network analysis failed')
  }

  return response.json()
}

export async function getObservabilitySummary(): Promise<ObservabilitySummary> {
  const response = await fetch(`${API_BASE}/observability/summary`)

  if (!response.ok) {
    throw await readApiError(response, 'Observability summary unavailable')
  }

  return response.json()
}

export async function getCases(options: CaseListOptions = {}): Promise<CaseSummary[]> {
  const params = new URLSearchParams()
  const normalizedStatus = options.status?.trim()
  if (normalizedStatus) {
    params.set('status', normalizedStatus)
  }
  const query = params.toString()
  const response = await fetch(`${API_BASE}/cases${query ? `?${query}` : ''}`)

  if (!response.ok) {
    throw new Error('Case list unavailable')
  }

  return response.json()
}

export async function getCase(caseId: string): Promise<CaseDetail> {
  const response = await fetch(`${API_BASE}/cases/${caseId}`)

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Case detail unavailable' }))
    throw new Error(error.detail || 'Case detail unavailable')
  }

  return response.json()
}

export async function triggerCaseReview(caseId: string): Promise<CaseReviewResult> {
  const response = await fetch(`${API_BASE}/cases/${caseId}/review`, {
    method: 'POST',
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Case review failed' }))
    throw new Error(error.detail || 'Case review failed')
  }

  return response.json()
}

export async function getCorrections(): Promise<CorrectionRecord[]> {
  const response = await fetch(`${API_BASE}/corrections`)

  if (!response.ok) {
    throw new Error('Corrections unavailable')
  }

  return response.json()
}

export async function requestHumanReview(
  caseId: string,
  request: HumanReviewRequest,
): Promise<HumanReviewResult> {
  const response = await fetch(`${API_BASE}/cases/${caseId}/human-review/request`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Human review request failed' }))
    throw new Error(error.detail || 'Human review request failed')
  }

  return response.json()
}

export async function submitHumanReview(
  caseId: string,
  request: HumanReviewSubmission,
): Promise<HumanReviewResult> {
  const response = await fetch(`${API_BASE}/cases/${caseId}/human-review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Human review submission failed' }))
    throw new Error(error.detail || 'Human review submission failed')
  }

  return response.json()
}
