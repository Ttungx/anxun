import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CaseDecisionTrace } from './CaseDecisionTrace'

describe('CaseDecisionTrace', () => {
  it('renders runtime, review decision, confidence, reason, and trace entries', () => {
    render(
      <CaseDecisionTrace
        runtime="langgraph"
        review={{
          decision: 'correct',
          final_label: 'C2',
          final_confidence: 0.94,
          reason: 'cross-edge beaconing confirmed',
        }}
        decisionTrace={[
          { step: 'context_received', reason: 'raw window attached' },
          { step: 'review_completed', final_label: 'C2' },
        ]}
      />,
    )

    expect(screen.getByText('决策轨迹')).toBeInTheDocument()
    expect(screen.getByText('runtime: langgraph')).toBeInTheDocument()
    expect(screen.getByText('decision: correct')).toBeInTheDocument()
    expect(screen.getByText('final_label: C2')).toBeInTheDocument()
    expect(screen.getByText('confidence: 0.94')).toBeInTheDocument()
    expect(screen.getByText('reason: cross-edge beaconing confirmed')).toBeInTheDocument()
    expect(screen.getByText('reason=raw window attached')).toBeInTheDocument()
    expect(screen.getByText('final_label=C2')).toBeInTheDocument()
  })

  it('renders empty trace state while preserving review summary', () => {
    render(<CaseDecisionTrace runtime={null} review={{ decision: 'unavailable' }} decisionTrace={[]} />)

    expect(screen.getByText('runtime: 未记录')).toBeInTheDocument()
    expect(screen.getByText('decision: unavailable')).toBeInTheDocument()
    expect(screen.getByText('暂无详细决策轨迹')).toBeInTheDocument()
  })
})
