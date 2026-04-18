import styles from '../pages/ArchivePage.module.css'

type ArchiveFilterBarProps = {
  reportCount: number
  caseCount: number
  selectedReportId: string | null
  caseEdgeFilter: string
}

export function ArchiveFilterBar({
  reportCount,
  caseCount,
  selectedReportId,
  caseEdgeFilter,
}: ArchiveFilterBarProps) {
  return (
    <section className={styles.filterBar} data-section-block="true" aria-label="归档筛选概览">
      <div className={styles.filterBlock}>
        <span className={styles.eyebrow}>Archive Scope</span>
        <strong>归档统计</strong>
        <span>{reportCount} 份历史报告 · {caseCount} 个案件</span>
      </div>
      <div className={styles.filterChips}>
        <span className={styles.filterChip}>当前案件筛选 {caseEdgeFilter === 'all' ? '全部 edge' : caseEdgeFilter}</span>
        <span className={styles.filterChip}>当前归档 {selectedReportId ?? '最新归档'}</span>
      </div>
    </section>
  )
}
