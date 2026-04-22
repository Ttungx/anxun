import type { CentralReportingMeta, PipelineStage } from '../../types/api'

export type ProgressHealth = 'active' | 'slow' | 'stalled' | 'failed'
export type EdgeNodeStatus =
  | 'pending'
  | 'waiting'
  | 'unknown'
  | 'active'
  | 'slow'
  | 'stalled'
  | 'failed'
  | 'done'
  | 'partial'

export function deriveProgressHealth(input: {
  taskStatus: string
  lastProgressAt?: string | null
  now: string
  heartbeatGraceMs?: number
}): ProgressHealth {
  if (input.taskStatus === 'failed') return 'failed'
  if (!input.lastProgressAt) return 'slow'

  const threshold = input.heartbeatGraceMs ?? 30_000
  const ageMs = Date.parse(input.now) - Date.parse(input.lastProgressAt)
  const activeThresholdMs = Math.min(5_000, threshold)
  if (ageMs <= activeThresholdMs) return 'active'
  return ageMs > threshold ? 'stalled' : 'slow'
}

export function buildEdgeNodeCards(input: {
  targetEdgeIds: string[]
  liveEdgeId: string | null
  overallProgress: number
  stageProgress: number
  stageLabel: string
  taskStatus: string
}): Array<
  | { kind: 'cluster'; label: string; meta: string; total: number; liveCount: number }
  | {
      kind: 'edge'
      label: string
      progress: number | null
      progressMode: 'live' | 'status-only'
      status: EdgeNodeStatus
    }
> {
  const taskLevelStatus: EdgeNodeStatus =
    input.taskStatus === 'completed'
      ? 'done'
      : input.taskStatus === 'failed'
        ? 'failed'
        : input.taskStatus === 'stalled'
          ? 'stalled'
          : input.taskStatus === 'active'
            ? 'active'
            : input.taskStatus === 'pending'
              ? 'pending'
              : 'unknown'
  const total = input.targetEdgeIds.length
  const liveCount = input.liveEdgeId ? 1 : 0
  const cluster = {
    kind: 'cluster' as const,
    label: 'edge cluster',
    meta: `${liveCount} live / ${total} total`,
    total,
    liveCount,
  }

  const edges = input.targetEdgeIds.map((edgeId) => ({
    kind: 'edge' as const,
    label: edgeId,
    progress: edgeId === input.liveEdgeId ? input.stageProgress : null,
    progressMode: edgeId === input.liveEdgeId ? ('live' as const) : ('status-only' as const),
    status:
      edgeId === input.liveEdgeId || !input.liveEdgeId
        ? taskLevelStatus
        : taskLevelStatus === 'active' || taskLevelStatus === 'stalled'
          ? ('waiting' as const)
          : taskLevelStatus,
  }))

  return [cluster, ...edges]
}

export function buildCentralAgentState(input: {
  stage: PipelineStage
  centralReporting: CentralReportingMeta | null
}) {
  if (input.centralReporting?.error || input.centralReporting?.status === 'failed') {
    return { label: '失败', tone: 'failed' as const }
  }
  if (input.centralReporting?.status === 'uploaded' || input.centralReporting?.status === 'stored') {
    return { label: '完成', tone: 'done' as const }
  }
  if (input.stage === 'completed') {
    return { label: '完成', tone: 'done' as const }
  }
  if (input.stage === 'archive_report') {
    return { label: '归档中', tone: 'active' as const }
  }
  return { label: '等待接收', tone: 'queued' as const }
}

export function summarizeStageCounters(stageCounters: Record<string, number>): string[] {
  const lines: string[] = []
  const knownProgressPairs: Array<[number | undefined, number | undefined]> = [
    [stageCounters.packets_ingested, stageCounters.total_packets],
    [
      stageCounters.completed ?? stageCounters.processed ?? stageCounters.windows_completed,
      stageCounters.total ?? stageCounters.total_windows ?? stageCounters.total_packets,
    ],
  ]
  for (const [completed, total] of knownProgressPairs) {
    if (typeof completed === 'number' && typeof total === 'number' && total > 0) {
      lines.push(`${completed} / ${total}`)
      break
    }
  }
  if ('queued' in stageCounters || 'inflight' in stageCounters) {
    lines.push(`${stageCounters.queued ?? 0} queued / ${stageCounters.inflight ?? 0} inflight`)
  }
  if (lines.length === 0) {
    const fallback = Object.entries(stageCounters).slice(0, 2)
    if (fallback.length > 0) {
      lines.push(fallback.map(([key, value]) => `${key}: ${value}`).join(' / '))
    }
  }
  return lines
}
