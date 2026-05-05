import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CaseActionLedger } from './CaseActionLedger'

describe('CaseActionLedger', () => {
  it('renders action type, status, edge id, timestamps, and payload summary', () => {
    render(
      <CaseActionLedger
        actions={[
          {
            action_id: 'action-001',
            case_id: 'case-001',
            event_id: 'event-001',
            edge_id: 'edge-a',
            action_type: 'track_entity',
            status: 'applied',
            payload: { entity: '10.0.0.5', action_type: 'track_entity' },
            dispatched_at: '2026-05-05T10:01:00Z',
            acknowledged_at: '2026-05-05T10:02:00Z',
            applied_at: '2026-05-05T10:03:00Z',
            runtime: 'legacy',
          },
        ]}
      />,
    )

    expect(screen.getByText('动作账本')).toBeInTheDocument()
    expect(screen.getByText('track_entity')).toBeInTheDocument()
    expect(screen.getByText('applied')).toBeInTheDocument()
    expect(screen.getByText('edge-a')).toBeInTheDocument()
    expect(screen.getByText('action_type=track_entity')).toBeInTheDocument()
    expect(screen.getByText('派发: 2026-05-05T10:01:00Z')).toBeInTheDocument()
    expect(screen.getByText('确认: 2026-05-05T10:02:00Z')).toBeInTheDocument()
    expect(screen.getByText('生效: 2026-05-05T10:03:00Z')).toBeInTheDocument()
  })

  it('renders an empty state without actions', () => {
    render(<CaseActionLedger actions={[]} />)

    expect(screen.getByText('暂无动作记录')).toBeInTheDocument()
  })
})
