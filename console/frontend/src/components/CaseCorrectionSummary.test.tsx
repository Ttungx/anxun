import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CaseCorrectionSummary } from './CaseCorrectionSummary'

describe('CaseCorrectionSummary', () => {
  it('renders selected-case correction label transition and reason', () => {
    render(
      <CaseCorrectionSummary
        corrections={[
          {
            record_id: 'correction-001',
            case_id: 'case-001',
            event_id: 'event-001',
            edge_id: 'edge-a',
            flow_id: 'flow-001',
            edge_label: 'Unknown',
            edge_confidence: 0.42,
            central_label: 'C2',
            central_confidence: 0.91,
            correction_reason: 'context confirmed beaconing',
            initial_evidence_summary: {},
            retrieved_context_summary: {},
            model_versions: {},
            review_status: 'confirmed',
            created_at: '2026-05-05T10:04:00Z',
          },
        ]}
      />,
    )

    expect(screen.getByText('纠错沉淀')).toBeInTheDocument()
    expect(screen.getByText('Unknown → C2')).toBeInTheDocument()
    expect(screen.getByText('edge-a')).toBeInTheDocument()
    expect(screen.getByText('context confirmed beaconing')).toBeInTheDocument()
    expect(screen.getByText('confirmed')).toBeInTheDocument()
  })

  it('renders an empty state without corrections', () => {
    render(<CaseCorrectionSummary corrections={[]} />)

    expect(screen.getByText('暂无纠错记录')).toBeInTheDocument()
  })
})
