import type { EdgeReportHistoryItem } from '../types/api'
import { formatConsoleTimestamp, joinClassNames } from '../lib/ui'
import styles from '../pages/ArchivePage.module.css'

type ArchiveListPanelProps = {
  reports: EdgeReportHistoryItem[]
  selectedReportId: string | null
  loading: boolean
  error: string | null
  onSelectReport: (reportId: string) => void
}

export function ArchiveListPanel({
  reports,
  selectedReportId,
  loading,
  error,
  onSelectReport,
}: ArchiveListPanelProps) {
  return (
    <section className={styles.listPanel} data-section-block="true" aria-label="归档列表">
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Archive List</span>
        <h2 className={styles.sectionTitle}>归档列表</h2>
        <p className={styles.sectionLead}>
          左侧保持轻量列表视图，帮助用户在阅读详情前先建立时间线和风险分布感。
        </p>
      </div>

      {loading && <div className={styles.emptyState}>历史报告加载中...</div>}
      {error && <div className={styles.emptyState}>{error}</div>}
      {!loading && !error && reports.length === 0 && (
        <div className={styles.emptyState}>当前还没有可切换的归档记录。</div>
      )}

      {!loading && !error && reports.length > 0 && (
        <div className={styles.archiveList}>
          {reports.map((report) => {
            const active = report.report_id === selectedReportId

            return (
              <button
                key={report.report_id}
                type="button"
                className={joinClassNames(styles.archiveRow, active && styles.archiveRowActive)}
                aria-pressed={active}
                aria-label={`查看 ${formatConsoleTimestamp(report.generated_at)} 归档`}
                onClick={() => onSelectReport(report.report_id)}
              >
                <strong>{report.summary.headline}</strong>
                <span>生成时间 {formatConsoleTimestamp(report.generated_at)}</span>
                <span>风险 {report.summary.risk_level} · 威胁 {report.summary.threat_count}</span>
              </button>
            )
          })}
        </div>
      )}
    </section>
  )
}
