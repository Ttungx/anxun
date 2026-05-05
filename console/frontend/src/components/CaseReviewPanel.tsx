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
  corrections: CorrectionRecord[]
  listLoading: boolean
  detailLoading: boolean
  listError: string | null
  detailError: string | null
  reviewBusy: boolean
  caseEdgeFilter: string
  availableEdgeIds: string[]
  onSelectCase: (caseId: string) => void
  onRefreshReview: () => void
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
  corrections,
  listLoading,
  detailLoading,
  listError,
  detailError,
  reviewBusy,
  caseEdgeFilter,
  availableEdgeIds,
  onSelectCase,
  onRefreshReview,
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
              <button
                type="button"
                onClick={onRefreshReview}
                disabled={reviewBusy}
              >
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
