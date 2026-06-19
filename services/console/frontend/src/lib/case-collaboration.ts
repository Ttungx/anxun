import type { CaseActionRecord, CaseTimelineEntry } from '../types/api'

const PREFERRED_PAYLOAD_KEYS = [
  'decision',
  'action_type',
  'edge_id',
  'event_id',
  'level',
  'reason',
  'final_label',
  'status',
]

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function compactValue(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

function truncate(value: string, maxLength: number): string {
  if (value.length <= maxLength) return value
  return `${value.slice(0, Math.max(maxLength - 1, 0))}…`
}

export function summarizePayload(payload: unknown, maxLength = 120): string {
  if (!isRecord(payload) || Object.keys(payload).length === 0) {
    return '无结构化载荷'
  }

  const parts = PREFERRED_PAYLOAD_KEYS.flatMap((key) => {
    if (!(key in payload)) return []
    const value = compactValue(payload[key])
    return value ? [`${key}=${value}`] : []
  })

  if (parts.length > 0) {
    return truncate(parts.slice(0, 3).join(' · '), maxLength)
  }

  return truncate(JSON.stringify(payload), maxLength)
}

export function sortTimelineEntries(entries: CaseTimelineEntry[] = []): CaseTimelineEntry[] {
  return [...entries].sort((left, right) => {
    const leftTime = Date.parse(left.created_at)
    const rightTime = Date.parse(right.created_at)
    return (Number.isNaN(leftTime) ? 0 : leftTime) - (Number.isNaN(rightTime) ? 0 : rightTime)
  })
}

export function formatOptionalTimestamp(value?: string | null): string {
  return value || '未记录'
}

export function getCaseTimelineCount(caseLike: { timeline?: CaseTimelineEntry[] }): number {
  return caseLike.timeline?.length ?? 0
}

export function getCaseActionCount(caseLike: { actions?: Array<Partial<CaseActionRecord>> }): number {
  return caseLike.actions?.length ?? 0
}
