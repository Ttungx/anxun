import { describe, expect, it } from 'vitest'
import {
  formatOptionalTimestamp,
  getCaseActionCount,
  getCaseTimelineCount,
  sortTimelineEntries,
  summarizePayload,
} from './case-collaboration'

const timeline = [
  {
    entry_type: 'case_reviewed',
    payload: { decision: 'confirm' },
    created_at: '2026-05-05T10:02:00Z',
  },
  {
    entry_type: 'event_ingested',
    payload: { event_id: 'event-001' },
    created_at: '2026-05-05T10:01:00Z',
  },
]

describe('case collaboration helpers', () => {
  it('summarizes payloads using meaningful keys first', () => {
    expect(
      summarizePayload({ action_type: 'track_entity', edge_id: 'edge-a', ignored: 'value' }),
    ).toBe('action_type=track_entity · edge_id=edge-a')
  })

  it('summarizes unknown payloads with compact truncated json', () => {
    const summary = summarizePayload({ nested: { a: 1 }, long: 'x'.repeat(200) }, 60)

    expect(summary.length).toBeLessThanOrEqual(61)
    expect(summary).toContain('nested')
  })

  it('renders empty payload summaries defensively', () => {
    expect(summarizePayload({})).toBe('无结构化载荷')
    expect(summarizePayload(null)).toBe('无结构化载荷')
  })

  it('sorts timeline entries by created_at ascending', () => {
    expect(sortTimelineEntries(timeline).map((entry) => entry.entry_type)).toEqual([
      'event_ingested',
      'case_reviewed',
    ])
  })

  it('counts optional timeline and action collections', () => {
    expect(getCaseTimelineCount({ timeline })).toBe(2)
    expect(getCaseActionCount({ actions: [{ action_id: 'action-001' }] })).toBe(1)
    expect(getCaseActionCount({})).toBe(0)
  })

  it('formats missing timestamps as a readable placeholder', () => {
    expect(formatOptionalTimestamp(null)).toBe('未记录')
    expect(formatOptionalTimestamp('2026-05-05T10:01:00Z')).toBe('2026-05-05T10:01:00Z')
  })
})
