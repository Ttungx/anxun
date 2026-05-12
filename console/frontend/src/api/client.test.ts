import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getCases,
  getObservabilitySummary,
  requestHumanReview,
  sendChatMessage,
  submitHumanReview,
} from './client'

function mockFetchOnce(body: unknown, ok = true) {
  const response = {
    ok,
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api client', () => {
  it('sends chat messages to the console chat proxy', async () => {
    mockFetchOnce({
      message_id: 'chat-001',
      reply: 'edge-2 has the strongest signal',
      analysis: { edge_id: 'edge-2' },
      timestamp: '2026-05-12T10:00:00Z',
      degraded: false,
    })

    const response = await sendChatMessage({
      message: 'Which edge should I inspect?',
      scope: 'edge',
      edge_id: 'edge-2',
    })

    expect(fetch).toHaveBeenCalledWith('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: 'Which edge should I inspect?',
        scope: 'edge',
        edge_id: 'edge-2',
      }),
      signal: undefined,
    })
    expect(response.reply).toBe('edge-2 has the strongest signal')
    expect(response.degraded).toBe(false)
  })

  it('surfaces chat proxy errors', async () => {
    mockFetchOnce({ detail: 'central-agent unavailable' }, false)

    await expect(sendChatMessage({ message: 'status?', scope: 'network' })).rejects.toThrow(
      'central-agent unavailable',
    )
  })

  it('loads case summaries with an optional status filter', async () => {
    mockFetchOnce([{ case_id: 'case-queued', status: 'needs_human_review' }])

    const cases = await getCases({ status: 'needs_human_review' })

    expect(fetch).toHaveBeenCalledWith('/api/cases?status=needs_human_review')
    expect(cases[0].status).toBe('needs_human_review')
  })

  it('loads central observability summary for P6 dashboards', async () => {
    mockFetchOnce({
      generated_at: '2026-05-01T08:00:00Z',
      case_count_by_status: { resolved: 2 },
      timeline_event_count_by_agent_role: { review: 3 },
      timeline_event_count_by_type: { case_reviewed: 3 },
      timeline_event_count_by_role_and_type: { review: { case_reviewed: 3 } },
      action_count_by_status: { sent: 1 },
      action_failure_rate: 0,
      review_decision_latency_ms_avg: 1200,
    })

    const summary = await getObservabilitySummary()

    expect(fetch).toHaveBeenCalledWith('/api/observability/summary')
    expect(summary.case_count_by_status.resolved).toBe(2)
    expect(summary.review_decision_latency_ms_avg).toBe(1200)
  })

  it('requests human review for a case', async () => {
    mockFetchOnce({ status: 'queued', case: { case_id: 'case-001', status: 'needs_human_review' } })

    const result = await requestHumanReview('case-001', {
      reason: 'Needs analyst confirmation',
    })

    expect(fetch).toHaveBeenCalledWith('/api/cases/case-001/human-review/request', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason: 'Needs analyst confirmation' }),
    })
    expect(result.status).toBe('queued')
  })

  it('submits a human review decision', async () => {
    mockFetchOnce({ status: 'recorded', case: { case_id: 'case-001', status: 'dismissed' } })

    const result = await submitHumanReview('case-001', {
      final_label: 'Benign',
      reason: 'Known update job',
      notes: 'Matched maintenance window.',
    })

    expect(fetch).toHaveBeenCalledWith('/api/cases/case-001/human-review', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        final_label: 'Benign',
        reason: 'Known update job',
        notes: 'Matched maintenance window.',
      }),
    })
    expect(result.status).toBe('recorded')
  })
})
