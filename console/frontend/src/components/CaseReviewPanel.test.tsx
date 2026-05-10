import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { CaseDetail, CaseSummary, CorrectionRecord } from '../types/api'
import { CaseReviewPanel } from './CaseReviewPanel'

const caseSummary: CaseSummary = {
  case_id: 'case-001',
  primary_event_id: 'event-001',
  status: 'open',
  priority: 'high',
  edge_ids: ['edge-a'],
  opened_at: '2026-05-05T10:00:00Z',
  updated_at: '2026-05-05T10:05:00Z',
  final_label: 'C2',
  final_confidence: 0.94,
  resolution_reason: 'cross-edge beaconing confirmed',
}

const caseDetail: CaseDetail = {
  ...caseSummary,
  correlation_summary: {
    case_id: 'case-001',
    event_count: 1,
    edge_count: 1,
    edge_ids: ['edge-a'],
    label_counts: { C2: 1 },
    cross_edge_signal_count: 0,
    cross_edge_signals: [],
    time_window: {
      first_reported_at: '2026-05-05T10:00:00Z',
      last_reported_at: '2026-05-05T10:01:00Z',
      window_seconds: 60,
    },
  },
  events: [],
  timeline: [
    {
      entry_type: 'edge_action_dispatched',
      agent_role: 'action',
      runtime: 'langgraph',
      created_at: '2026-05-05T10:02:00Z',
      payload: { action_type: 'track_entity', edge_id: 'edge-a' },
    },
  ],
  actions: [
    {
      action_id: 'action-001',
      case_id: 'case-001',
      event_id: 'event-001',
      edge_id: 'edge-a',
      action_type: 'track_entity',
      status: 'applied',
      payload: { action_type: 'track_entity' },
      dispatched_at: '2026-05-05T10:02:00Z',
      acknowledged_at: '2026-05-05T10:03:00Z',
      applied_at: '2026-05-05T10:04:00Z',
      runtime: 'langgraph',
    },
  ],
  runtime: 'langgraph',
  decision_trace: [{ step: 'review_completed', final_label: 'C2' }],
  review: {
    decision: 'confirm',
    final_label: 'C2',
    final_confidence: 0.94,
    reason: 'cross-edge beaconing confirmed',
  },
}

const corrections: CorrectionRecord[] = [
  {
    record_id: 'correction-001',
    case_id: 'case-001',
    event_id: 'event-001',
    edge_id: 'edge-a',
    flow_id: 'flow-001',
    edge_label: 'Unknown',
    edge_confidence: 0.42,
    central_label: 'C2',
    central_confidence: 0.94,
    correction_reason: 'review corrected the label',
    initial_evidence_summary: {},
    retrieved_context_summary: {},
    model_versions: {},
    review_status: 'confirmed',
    created_at: '2026-05-05T10:05:00Z',
  },
]

describe('CaseReviewPanel collaboration cockpit', () => {
  it('renders summary counts and closed-loop panels for selected case', () => {
    render(
      <CaseReviewPanel
        cases={[caseSummary]}
        selectedCaseId="case-001"
        selectedCase={caseDetail}
        selectedCaseSnapshot={caseDetail}
        humanReviewQueue={[]}
        corrections={corrections}
        listLoading={false}
        detailLoading={false}
        listError={null}
        detailError={null}
        reviewBusy={false}
        humanReviewBusy={false}
        caseEdgeFilter="all"
        availableEdgeIds={['edge-a']}
        onSelectCase={vi.fn()}
        onRefreshReview={vi.fn()}
        onRequestHumanReview={vi.fn()}
        onSubmitHumanReview={vi.fn()}
        onCaseEdgeFilterChange={vi.fn()}
      />,
    )

    expect(screen.getByText('协同事件 1')).toBeInTheDocument()
    expect(screen.getByText('动作记录 1')).toBeInTheDocument()
    expect(screen.getAllByText('纠错记录 1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('runtime: langgraph').length).toBeGreaterThan(0)
    expect(screen.getByText('协同时间线')).toBeInTheDocument()
    expect(screen.getByText('动作账本')).toBeInTheDocument()
    expect(screen.getByText('决策轨迹')).toBeInTheDocument()
    expect(screen.getByText('纠错沉淀')).toBeInTheDocument()
  })

  it('keeps case selection callback behavior', () => {
    const onSelectCase = vi.fn()

    render(
      <CaseReviewPanel
        cases={[caseSummary]}
        selectedCaseId={null}
        selectedCase={null}
        humanReviewQueue={[]}
        corrections={[]}
        listLoading={false}
        detailLoading={false}
        listError={null}
        detailError={null}
        reviewBusy={false}
        humanReviewBusy={false}
        caseEdgeFilter="all"
        availableEdgeIds={[]}
        onSelectCase={onSelectCase}
        onRefreshReview={vi.fn()}
        onRequestHumanReview={vi.fn()}
        onSubmitHumanReview={vi.fn()}
        onCaseEdgeFilterChange={vi.fn()}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: /case-001/ }))

    expect(onSelectCase).toHaveBeenCalledWith('case-001')
  })

  it('queues a selected case for human review', () => {
    const onRequestHumanReview = vi.fn()

    render(
      <CaseReviewPanel
        cases={[caseSummary]}
        selectedCaseId="case-001"
        selectedCase={caseDetail}
        humanReviewQueue={[]}
        corrections={[]}
        listLoading={false}
        detailLoading={false}
        listError={null}
        detailError={null}
        reviewBusy={false}
        humanReviewBusy={false}
        caseEdgeFilter="all"
        availableEdgeIds={[]}
        onSelectCase={vi.fn()}
        onRefreshReview={vi.fn()}
        onRequestHumanReview={onRequestHumanReview}
        onSubmitHumanReview={vi.fn()}
        onCaseEdgeFilterChange={vi.fn()}
      />,
    )

    fireEvent.change(screen.getByLabelText('人工复核申请原因'), {
      target: { value: 'Need analyst confirmation' },
    })
    fireEvent.click(screen.getByRole('button', { name: '加入人工复核队列' }))

    expect(onRequestHumanReview).toHaveBeenCalledWith({
      caseId: 'case-001',
      reason: 'Need analyst confirmation',
    })
  })

  it('submits a human review decision when case is queued', () => {
    const queuedCase = {
      ...caseDetail,
      status: 'needs_human_review',
    }
    const onSubmitHumanReview = vi.fn()

    render(
      <CaseReviewPanel
        cases={[{ ...caseSummary, status: 'needs_human_review' }]}
        selectedCaseId="case-001"
        selectedCase={queuedCase}
        humanReviewQueue={[{ ...caseSummary, status: 'needs_human_review' }]}
        corrections={corrections}
        listLoading={false}
        detailLoading={false}
        listError={null}
        detailError={null}
        reviewBusy={false}
        humanReviewBusy={false}
        caseEdgeFilter="all"
        availableEdgeIds={[]}
        onSelectCase={vi.fn()}
        onRefreshReview={vi.fn()}
        onRequestHumanReview={vi.fn()}
        onSubmitHumanReview={onSubmitHumanReview}
        onCaseEdgeFilterChange={vi.fn()}
      />,
    )

    fireEvent.change(screen.getByLabelText('人工最终标签'), {
      target: { value: 'Benign' },
    })
    fireEvent.change(screen.getByLabelText('人工复核结论'), {
      target: { value: 'Known update job' },
    })
    fireEvent.change(screen.getByLabelText('人工复核备注'), {
      target: { value: 'Matched maintenance window.' },
    })
    fireEvent.click(screen.getByRole('button', { name: '提交人工复核' }))

    expect(onSubmitHumanReview).toHaveBeenCalledWith({
      caseId: 'case-001',
      finalLabel: 'Benign',
      reason: 'Known update job',
      notes: 'Matched maintenance window.',
    })
  })

  it('renders the server-backed human review queue separately from the visible case list', () => {
    const queuedCase: CaseSummary = {
      ...caseSummary,
      case_id: 'case-queued',
      primary_event_id: 'event-queued',
      status: 'needs_human_review',
      resolution_reason: 'Needs analyst confirmation',
    }

    render(
      <CaseReviewPanel
        cases={[caseSummary]}
        selectedCaseId="case-001"
        selectedCase={caseDetail}
        humanReviewQueue={[queuedCase]}
        corrections={[]}
        listLoading={false}
        detailLoading={false}
        listError={null}
        detailError={null}
        reviewBusy={false}
        humanReviewBusy={false}
        caseEdgeFilter="all"
        availableEdgeIds={[]}
        onSelectCase={vi.fn()}
        onRefreshReview={vi.fn()}
        onRequestHumanReview={vi.fn()}
        onSubmitHumanReview={vi.fn()}
        onCaseEdgeFilterChange={vi.fn()}
      />,
    )

    expect(screen.getByText('队列案件 1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'case-queued' })).toBeInTheDocument()
  })
})
