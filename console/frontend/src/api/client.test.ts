import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getCases,
  getObservabilitySummary,
  getScenario,
  getScenarioRun,
  getScenarios,
  requestHumanReview,
  startScenarioDryRun,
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

describe('scenario api client', () => {
  it('loads scenario summaries', async () => {
    mockFetchOnce([{ scenario_id: 'apt-lateral', title: 'APT', step_count: 3 }])

    const scenarios = await getScenarios()

    expect(fetch).toHaveBeenCalledWith('/api/scenarios')
    expect(scenarios[0].scenario_id).toBe('apt-lateral')
  })

  it('loads scenario detail', async () => {
    mockFetchOnce({ scenario_id: 'evidence-thin', steps: [] })

    const scenario = await getScenario('evidence-thin')

    expect(fetch).toHaveBeenCalledWith('/api/scenarios/evidence-thin', undefined)
    expect(scenario.scenario_id).toBe('evidence-thin')
  })

  it('starts scenario dry-run', async () => {
    mockFetchOnce({ run_id: 'scenario-run-001', scenario_id: 'false-positive' })

    const run = await startScenarioDryRun('false-positive')

    expect(fetch).toHaveBeenCalledWith('/api/scenarios/false-positive/dry-run', {
      method: 'POST',
      signal: undefined,
    })
    expect(run.run_id).toBe('scenario-run-001')
  })

  it('loads scenario run', async () => {
    mockFetchOnce({ run_id: 'scenario-run-001', status: 'completed_dry_run' })

    const run = await getScenarioRun('scenario-run-001')

    expect(fetch).toHaveBeenCalledWith('/api/scenarios/runs/scenario-run-001', undefined)
    expect(run.status).toBe('completed_dry_run')
  })

  it('surfaces scenario errors', async () => {
    mockFetchOnce({ detail: 'Scenario not found' }, false)

    await expect(getScenario('missing')).rejects.toThrow('Scenario not found')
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
