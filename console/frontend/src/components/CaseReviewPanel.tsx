import { useEffect, useState } from 'react'
import type { CaseDetail, CaseSummary, CorrectionRecord } from '../types/api'
import { getCaseActionCount, getCaseTimelineCount } from '../lib/case-collaboration'
import { CaseActionLedger } from './CaseActionLedger'
import { CaseCollaborationTimeline } from './CaseCollaborationTimeline'
import { CaseCorrectionSummary } from './CaseCorrectionSummary'
import { CaseDecisionTrace } from './CaseDecisionTrace'

type CaseReviewPanelProps = {
  cases: CaseSummary[]
  selectedCaseId: string | null
  selectedCase: CaseDetail | null
  selectedCaseSnapshot?: CaseDetail | null
  humanReviewQueue: CaseSummary[]
  corrections: CorrectionRecord[]
  listLoading: boolean
  detailLoading: boolean
  listError: string | null
  detailError: string | null
  reviewBusy: boolean
  humanReviewBusy: boolean
  caseEdgeFilter: string
  availableEdgeIds: string[]
  onSelectCase: (caseId: string) => void
  onRefreshReview: () => void
  onRequestHumanReview: (request: { caseId: string; reason: string }) => void
  onSubmitHumanReview: (request: {
    caseId: string
    finalLabel: string
    reason: string
    notes: string
  }) => void
  onCaseEdgeFilterChange: (edgeId: string) => void
}

function formatFinalLabel(caseDetail: CaseDetail | null): string {
  if (!caseDetail?.final_label) {
    return '待复核'
  }
  return caseDetail.final_label
}

function formatLatestDecision(caseDetail: CaseDetail | null): string {
  const decision = caseDetail?.review?.decision
  if (!decision) {
    return '未执行'
  }
  return decision
}

export function CaseReviewPanel({
  cases,
  selectedCaseId,
  selectedCase,
  selectedCaseSnapshot,
  humanReviewQueue,
  corrections,
  listLoading,
  detailLoading,
  listError,
  detailError,
  reviewBusy,
  humanReviewBusy,
  caseEdgeFilter,
  availableEdgeIds,
  onSelectCase,
  onRefreshReview,
  onRequestHumanReview,
  onSubmitHumanReview,
  onCaseEdgeFilterChange,
}: CaseReviewPanelProps) {
  const visibleCases = cases.filter((caseItem) => {
    if (caseEdgeFilter === 'all') return true
    return caseItem.edge_ids.includes(caseEdgeFilter)
  })

  const snapshotForSelectedCase =
    selectedCaseSnapshot && selectedCaseSnapshot.case_id === selectedCaseId
      ? selectedCaseSnapshot
      : null
  const caseForDisplay = selectedCase ?? snapshotForSelectedCase
  const signals = caseForDisplay?.correlation_summary?.cross_edge_signals ?? []

  const selectedCaseCorrections = (caseForDisplay
    ? corrections.filter((record) => record.case_id === caseForDisplay.case_id)
    : []
  ).sort((left, right) => {
    const leftTime = Date.parse(left.created_at)
    const rightTime = Date.parse(right.created_at)
    return (Number.isNaN(rightTime) ? 0 : rightTime) - (Number.isNaN(leftTime) ? 0 : leftTime)
  })
  const latestCorrection = selectedCaseCorrections[0] ?? null
  const timelineCount = caseForDisplay ? getCaseTimelineCount(caseForDisplay) : 0
  const actionCount = caseForDisplay ? getCaseActionCount(caseForDisplay) : 0
  const caseRuntime = caseForDisplay?.runtime ?? null
  const reviewQueue = humanReviewQueue.filter((caseItem) => {
    if (caseItem.status !== 'needs_human_review') return false
    if (caseEdgeFilter === 'all') return true
    return caseItem.edge_ids.includes(caseEdgeFilter)
  })

  const [queueReason, setQueueReason] = useState('')
  const [humanFinalLabel, setHumanFinalLabel] = useState('')
  const [humanReason, setHumanReason] = useState('')
  const [humanNotes, setHumanNotes] = useState('')

  useEffect(() => {
    setQueueReason('')
    setHumanFinalLabel(caseForDisplay?.final_label ?? latestCorrection?.central_label ?? '')
    setHumanReason(caseForDisplay?.resolution_reason ?? latestCorrection?.correction_reason ?? '')
    setHumanNotes(latestCorrection?.review_notes ?? '')
  }, [
    caseForDisplay?.case_id,
    caseForDisplay?.final_label,
    caseForDisplay?.resolution_reason,
    latestCorrection?.central_label,
    latestCorrection?.correction_reason,
    latestCorrection?.review_notes,
  ])

  const handleQueueRequest = () => {
    if (!caseForDisplay || !queueReason.trim()) return
    onRequestHumanReview({
      caseId: caseForDisplay.case_id,
      reason: queueReason.trim(),
    })
  }

  const handleHumanSubmit = () => {
    if (!caseForDisplay || !humanFinalLabel.trim() || !humanReason.trim()) return
    onSubmitHumanReview({
      caseId: caseForDisplay.case_id,
      finalLabel: humanFinalLabel.trim(),
      reason: humanReason.trim(),
      notes: humanNotes.trim(),
    })
  }

  return (
    <section aria-label="case review panel">
      <div>
        <h3>案件复核</h3>
      </div>

      {availableEdgeIds.length > 0 && (
        <div>
          <button type="button" onClick={() => onCaseEdgeFilterChange('all')}>
            全部案件
          </button>
          {availableEdgeIds.map((edgeId) => (
            <button key={edgeId} type="button" onClick={() => onCaseEdgeFilterChange(edgeId)}>
              {`按 ${edgeId} 筛选案件`}
            </button>
          ))}
        </div>
      )}

      {listError && cases.length === 0 && <p>{listError}</p>}
      {!listError && listLoading && cases.length === 0 && <p>案件加载中...</p>}
      {!listError && !listLoading && cases.length === 0 && (
        <p>暂无案件，等待 central-agent 生成 case。</p>
      )}

      {cases.length > 0 && (
        <div>
          <div>
            {visibleCases.map((caseItem) => (
              <button
                key={caseItem.case_id}
                type="button"
                onClick={() => onSelectCase(caseItem.case_id)}
                aria-pressed={caseItem.case_id === selectedCaseId}
              >
                <strong>{caseItem.case_id}</strong>
                <span>{caseItem.edge_ids.join(', ')}</span>
              </button>
            ))}
          </div>

          {caseForDisplay ? (
            <div>
              {detailLoading && <p>案件加载中...</p>}
              {!detailLoading && detailError && <p>{detailError}</p>}
              <p>案件 ID: {caseForDisplay.case_id}</p>
              <p>状态: {caseForDisplay.status}</p>
              <p>最终标签: {formatFinalLabel(caseForDisplay)}</p>
              <p>最近决策: {formatLatestDecision(caseForDisplay)}</p>
              <p>纠错记录 {selectedCaseCorrections.length}</p>
              {latestCorrection && <p>最近纠错标签: {latestCorrection.central_label}</p>}
              <div aria-label="case collaboration summary">
                <p>{`runtime: ${caseRuntime || '未记录'}`}</p>
                <p>{`协同事件 ${timelineCount}`}</p>
                <p>{`动作记录 ${actionCount}`}</p>
                <p>{`纠错记录 ${selectedCaseCorrections.length}`}</p>
              </div>
              <section aria-label="human review queue">
                <h4>待人工复核</h4>
                <p>{`队列案件 ${reviewQueue.length}`}</p>
                {reviewQueue.length === 0 ? (
                  <p>暂无待人工复核案件</p>
                ) : (
                  <div>
                    {reviewQueue.map((caseItem) => (
                      <button
                        key={caseItem.case_id}
                        type="button"
                        onClick={() => onSelectCase(caseItem.case_id)}
                      >
                        {caseItem.case_id}
                      </button>
                    ))}
                  </div>
                )}
                {caseForDisplay.status !== 'needs_human_review' ? (
                  <div>
                    <label htmlFor="human-review-request-reason">人工复核申请原因</label>
                    <textarea
                      id="human-review-request-reason"
                      value={queueReason}
                      onChange={(event) => setQueueReason(event.target.value)}
                    />
                    <button
                      type="button"
                      onClick={handleQueueRequest}
                      disabled={humanReviewBusy || !queueReason.trim()}
                    >
                      {humanReviewBusy ? '提交中...' : '加入人工复核队列'}
                    </button>
                  </div>
                ) : (
                  <div>
                    <label htmlFor="human-review-final-label">人工最终标签</label>
                    <input
                      id="human-review-final-label"
                      value={humanFinalLabel}
                      onChange={(event) => setHumanFinalLabel(event.target.value)}
                    />
                    <label htmlFor="human-review-reason">人工复核结论</label>
                    <textarea
                      id="human-review-reason"
                      value={humanReason}
                      onChange={(event) => setHumanReason(event.target.value)}
                    />
                    <label htmlFor="human-review-notes">人工复核备注</label>
                    <textarea
                      id="human-review-notes"
                      value={humanNotes}
                      onChange={(event) => setHumanNotes(event.target.value)}
                    />
                    <button
                      type="button"
                      onClick={handleHumanSubmit}
                      disabled={humanReviewBusy || !humanFinalLabel.trim() || !humanReason.trim()}
                    >
                      {humanReviewBusy ? '提交中...' : '提交人工复核'}
                    </button>
                  </div>
                )}
              </section>
              {signals.length > 0 && (
                <div>
                  <p>{`跨 Edge 信号 ${signals.length}`}</p>
                  {signals.slice(0, 3).map((signal) => (
                    <p key={`${signal.signal_type}-${signal.signal_value}`}>
                      {signal.signal_value}
                    </p>
                  ))}
                </div>
              )}
              <CaseCollaborationTimeline entries={caseForDisplay.timeline ?? []} />
              <CaseActionLedger actions={caseForDisplay.actions ?? []} />
              <CaseDecisionTrace
                runtime={caseForDisplay.runtime}
                review={caseForDisplay.review}
                decisionTrace={caseForDisplay.decision_trace ?? []}
              />
              <CaseCorrectionSummary corrections={selectedCaseCorrections} />
              <button type="button" onClick={onRefreshReview} disabled={reviewBusy}>
                {reviewBusy ? '复核中...' : '刷新并触发复核'}
              </button>
            </div>
          ) : (
            <p>
              {detailLoading
                ? '案件加载中...'
                : detailError || '选择一个案件以查看 central-agent 复核状态。'}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
