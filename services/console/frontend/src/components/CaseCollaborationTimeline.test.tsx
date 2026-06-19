import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CaseCollaborationTimeline } from './CaseCollaborationTimeline'

describe('CaseCollaborationTimeline', () => {
  it('renders timeline rows with agent role, type, runtime, and payload summary', () => {
    render(
      <CaseCollaborationTimeline
        entries={[
          {
            entry_type: 'edge_action_dispatched',
            agent_role: 'action',
            runtime: 'langgraph',
            created_at: '2026-05-05T10:02:00Z',
            payload: { action_type: 'track_entity', edge_id: 'edge-a' },
          },
        ]}
      />,
    )

    expect(screen.getByText('协同时间线')).toBeInTheDocument()
    expect(screen.getByText('action')).toBeInTheDocument()
    expect(screen.getByText('edge_action_dispatched')).toBeInTheDocument()
    expect(screen.getByText('runtime: langgraph')).toBeInTheDocument()
    expect(screen.getByText('action_type=track_entity · edge_id=edge-a')).toBeInTheDocument()
  })

  it('renders an empty state without throwing', () => {
    render(<CaseCollaborationTimeline entries={[]} />)

    expect(screen.getByText('暂无协同时间线事件')).toBeInTheDocument()
  })
})
