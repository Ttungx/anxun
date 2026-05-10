import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ObservabilitySummary } from '../types/api'
import { ObservabilitySection } from './ObservabilitySection'

const summary: ObservabilitySummary = {
  generated_at: '2026-05-01T08:00:00Z',
  case_count_by_status: {
    resolved: 2,
    needs_human_review: 1,
  },
  timeline_event_count_by_agent_role: {
    edge: 4,
    review: 3,
    action: 2,
  },
  timeline_event_count_by_type: {
    event_ingested: 4,
    case_reviewed: 3,
    action_dispatched: 2,
  },
  timeline_event_count_by_role_and_type: {
    review: {
      case_reviewed: 3,
    },
  },
  action_count_by_status: {
    sent: 1,
    applied: 1,
  },
  action_failure_rate: 0.125,
  review_decision_latency_ms_avg: 1200,
}

describe('ObservabilitySection', () => {
  it('renders P6 central observability metrics', () => {
    render(
      <ObservabilitySection
        summary={summary}
        isLoading={false}
        error={null}
      />,
    )

    expect(screen.getByText('P6 观测摘要')).toBeInTheDocument()
    const metrics = screen.getByText('案件总数').closest('div')
    expect(metrics).not.toBeNull()
    expect(within(metrics as HTMLElement).getByText('3')).toBeInTheDocument()
    const queueMetric = screen.getByText('待人工复核').closest('div')
    expect(queueMetric).not.toBeNull()
    expect(within(queueMetric as HTMLElement).getByText('1')).toBeInTheDocument()
    expect(screen.getByText('动作失败率')).toBeInTheDocument()
    expect(screen.getByText('12.5%')).toBeInTheDocument()
    expect(screen.getByText('平均复核延迟')).toBeInTheDocument()
    expect(screen.getByText('1200ms')).toBeInTheDocument()
    expect(screen.getByText('event_ingested')).toBeInTheDocument()
    expect(screen.getByText('case_reviewed')).toBeInTheDocument()
  })

  it('renders loading, error, and empty states defensively', () => {
    const { rerender } = render(
      <ObservabilitySection
        summary={null}
        isLoading
        error={null}
      />,
    )

    expect(screen.getByText('观测摘要加载中...')).toBeInTheDocument()

    rerender(
      <ObservabilitySection
        summary={null}
        isLoading={false}
        error="观测摘要不可用"
      />,
    )

    expect(screen.getByText('观测摘要不可用')).toBeInTheDocument()

    rerender(
      <ObservabilitySection
        summary={null}
        isLoading={false}
        error={null}
      />,
    )

    expect(screen.getByText('等待 central-agent 返回观测摘要。')).toBeInTheDocument()
  })
})
