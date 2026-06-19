import { ArchiveDetailPanel } from '../sections/ArchiveDetailPanel'
import { ArchiveFilterBar } from '../sections/ArchiveFilterBar'
import { ArchiveListPanel } from '../sections/ArchiveListPanel'
import type {
  CaseDetail,
  CaseSummary,
  CorrectionRecord,
  DetectionResult,
  EdgeReportHistoryItem,
} from '../types/api'
import styles from './ArchivePage.module.css'

type ArchivePageProps = {
  archive: {
    result: DetectionResult | null
    reportHistory: EdgeReportHistoryItem[]
    selectedReportId: string | null
    reportHistoryLoading: boolean
    reportHistoryError: string | null
    onSelectReport: (reportId: string) => void
  }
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

export function ArchivePage({ archive, caseReview }: ArchivePageProps) {
  return (
    <div className={styles.page}>
      <ArchiveFilterBar
        reportCount={archive.reportHistory.length}
        caseCount={caseReview.cases.length}
        selectedReportId={archive.selectedReportId}
        caseEdgeFilter={caseReview.caseEdgeFilter}
      />

      <div className={styles.splitLayout}>
        <ArchiveListPanel
          reports={archive.reportHistory}
          selectedReportId={archive.selectedReportId}
          loading={archive.reportHistoryLoading}
          error={archive.reportHistoryError}
          onSelectReport={archive.onSelectReport}
        />

        <ArchiveDetailPanel
          result={archive.result}
          reportHistory={archive.reportHistory}
          selectedReportId={archive.selectedReportId}
          reportHistoryLoading={archive.reportHistoryLoading}
          reportHistoryError={archive.reportHistoryError}
          onSelectReport={archive.onSelectReport}
          caseReview={caseReview}
        />
      </div>
    </div>
  )
}
