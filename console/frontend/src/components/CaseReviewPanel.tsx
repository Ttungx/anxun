import type { CaseDetail, CaseSummary, CorrectionRecord } from '../types/api'

type CaseReviewPanelProps = {
  cases: CaseSummary[]
  selectedCaseId: string | null
  selectedCase: CaseDetail | null
  corrections: CorrectionRecord[]
  listLoading: boolean
  detailLoading: boolean
  listError: string | null
  detailError: string | null
  reviewBusy: boolean
  onSelectCase: (caseId: string) => void
  onRefreshReview: () => void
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
  corrections,
  listLoading,
  detailLoading,
  listError,
  detailError,
  reviewBusy,
  onSelectCase,
  onRefreshReview,
}: CaseReviewPanelProps) {
  const selectedCaseCorrections = (selectedCase
    ? corrections.filter((record) => record.case_id === selectedCase.case_id)
    : []
  ).sort((left, right) => {
    const leftTime = Date.parse(left.created_at)
    const rightTime = Date.parse(right.created_at)
    return (Number.isNaN(rightTime) ? 0 : rightTime) - (Number.isNaN(leftTime) ? 0 : leftTime)
  })
  const latestCorrection = selectedCaseCorrections[0] ?? null

  return (
    <section aria-label="case review panel">
      <div>
        <span>Case Review</span>
        <h3>案件复核</h3>
      </div>

      {listError && cases.length === 0 && <p>{listError}</p>}
      {!listError && listLoading && cases.length === 0 && <p>案件加载中...</p>}
      {!listError && !listLoading && cases.length === 0 && (
        <p>暂无案件，等待 central-agent 生成 case。</p>
      )}

      {cases.length > 0 && (
        <div>
          <div>
            {cases.map((caseItem) => (
              <button
                key={caseItem.case_id}
                type="button"
                onClick={() => onSelectCase(caseItem.case_id)}
                aria-pressed={caseItem.case_id === selectedCaseId}
              >
                <strong>{caseItem.case_id}</strong>
                <span>{caseItem.status}</span>
              </button>
            ))}
          </div>

          {selectedCase ? (
            <div>
              {detailLoading && <p>案件加载中...</p>}
              {!detailLoading && detailError && <p>{detailError}</p>}
              <p>案件 ID: {selectedCase.case_id}</p>
              <p>状态: {selectedCase.status}</p>
              <p>最终标签: {formatFinalLabel(selectedCase)}</p>
              <p>最近决策: {formatLatestDecision(selectedCase)}</p>
              <p>纠错记录 {selectedCaseCorrections.length}</p>
              {latestCorrection && <p>最近纠错标签: {latestCorrection.central_label}</p>}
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
