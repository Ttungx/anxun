import { CaseReviewPanel } from '../components/CaseReviewPanel'
import { ResultArchive } from '../components/ResultArchive'
import type {
  CaseDetail,
  CaseSummary,
  CorrectionRecord,
  DetectionResult,
  EdgeReportHistoryItem,
} from '../types/api'
import styles from '../pages/ArchivePage.module.css'

type ArchiveDetailPanelProps = {
  result: DetectionResult | null
  reportHistory: EdgeReportHistoryItem[]
  selectedReportId: string | null
  reportHistoryLoading: boolean
  reportHistoryError: string | null
  onSelectReport: (reportId: string) => void
  caseReview: {
    cases: CaseSummary[]
    selectedCaseId: string | null
    selectedCase: CaseDetail | null
    selectedCaseSnapshot: CaseDetail | null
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
}

export function ArchiveDetailPanel({
  result,
  reportHistory,
  selectedReportId,
  reportHistoryLoading,
  reportHistoryError,
  onSelectReport,
  caseReview,
}: ArchiveDetailPanelProps) {
  return (
    <section className={styles.detailPanel} data-section-block="true" aria-label="归档详情">
      <ResultArchive
        result={result}
        reportHistory={reportHistory}
        selectedReportId={selectedReportId}
        reportHistoryLoading={reportHistoryLoading}
        reportHistoryError={reportHistoryError}
        onSelectReport={onSelectReport}
      />

      <section className={styles.caseReviewShell} aria-label="case review">
        <CaseReviewPanel
          cases={caseReview.cases}
          selectedCaseId={caseReview.selectedCaseId}
          selectedCase={caseReview.selectedCase}
          selectedCaseSnapshot={caseReview.selectedCaseSnapshot}
          humanReviewQueue={caseReview.humanReviewQueue}
          corrections={caseReview.corrections}
          listLoading={caseReview.listLoading}
          detailLoading={caseReview.detailLoading}
          listError={caseReview.listError}
          detailError={caseReview.detailError}
          reviewBusy={caseReview.reviewBusy}
          humanReviewBusy={caseReview.humanReviewBusy}
          caseEdgeFilter={caseReview.caseEdgeFilter}
          availableEdgeIds={caseReview.availableEdgeIds}
          onSelectCase={caseReview.onSelectCase}
          onRefreshReview={caseReview.onRefreshReview}
          onRequestHumanReview={caseReview.onRequestHumanReview}
          onSubmitHumanReview={caseReview.onSubmitHumanReview}
          onCaseEdgeFilterChange={caseReview.onCaseEdgeFilterChange}
        />
      </section>
    </section>
  )
}
