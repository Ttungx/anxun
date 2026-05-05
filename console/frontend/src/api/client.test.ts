import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getScenario,
  getScenarioRun,
  getScenarios,
  startScenarioDryRun,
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
})
