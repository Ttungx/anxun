import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ScenarioRun } from '../types/api'
import { ScenarioRunPanel } from './ScenarioRunPanel'

const run: ScenarioRun = {
  run_id: 'scenario-run-001',
  scenario_id: 'evidence-thin',
  status: 'completed_dry_run',
  created_at: '2026-05-05T10:00:00Z',
  updated_at: '2026-05-05T10:00:00Z',
  scenario_title: '证据稀薄触发上下文回拉',
  summary: 'review-agent 请求 context。',
  target_edges: ['edge1'],
  steps: [
    {
      step_id: 'edge1-thin',
      edge_id: 'edge1',
      sample: 'edge1-thin-evidence.pcapng',
      expected_label: 'Unknown',
      expected_agent_effect: 'review-agent 触发 context_requested。',
      delay_seconds: 0,
      status: 'skipped_no_pcap',
      dry_run_note: 'Step represented in dry-run only; skipped_no_pcap because the manifest has no pcap_path.',
    },
  ],
  expectation_report: [
    {
      check_id: 'requires_context_request',
      label: 'Requires context request',
      expected: true,
      status: 'dry_run_ready',
      note: 'Dry-run records whether context retrieval should appear in a real run.',
    },
  ],
}

describe('ScenarioRunPanel', () => {
  it('renders scenario dry-run steps and expectation checks', () => {
    render(<ScenarioRunPanel run={run} error={null} />)

    expect(screen.getByText('最近场景 Dry-run')).toBeInTheDocument()
    expect(screen.getByText('scenario-run-001')).toBeInTheDocument()
    expect(screen.getByText('completed_dry_run')).toBeInTheDocument()
    expect(screen.getByText('edge1-thin')).toBeInTheDocument()
    expect(screen.getByText('skipped_no_pcap')).toBeInTheDocument()
    expect(screen.getByText('Unknown')).toBeInTheDocument()
    expect(screen.getByText('Requires context request')).toBeInTheDocument()
    expect(screen.getByText('dry_run_ready')).toBeInTheDocument()
  })

  it('renders empty and error states', () => {
    const { rerender } = render(<ScenarioRunPanel run={null} error={null} />)
    expect(screen.getByText('尚未启动场景 dry-run')).toBeInTheDocument()

    rerender(<ScenarioRunPanel run={null} error="Dry-run 失败" />)
    expect(screen.getByText('Dry-run 失败')).toBeInTheDocument()
  })
})
