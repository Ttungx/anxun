import type { DetectionResult } from '../types/api'
import styles from '../pages/WorkspacePage.module.css'

type WorkspaceSnapshotSectionProps = {
  result: DetectionResult | null
}

export function WorkspaceSnapshotSection({ result }: WorkspaceSnapshotSectionProps) {
  const threatCount = result?.statistics.anomaly_flows_detected ?? 0
  const primaryLabel = result?.threats[0]?.classification.primary_label ?? '等待结果'
  const bandwidthSaved = result
    ? `${result.metrics.bandwidth_saved_percent.toFixed(1)}%`
    : '等待结果'
  const processingTime = result
    ? `${(result.meta.processing_time_ms / 1000).toFixed(2)}s`
    : '等待结果'

  return (
    <section
      className={styles.sectionBlock}
      data-section-block="true"
      aria-labelledby="workspace-snapshot-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Detection Snapshot</span>
        <h2 id="workspace-snapshot-title" className={styles.sectionTitle}>
          结果快照
        </h2>
        <p className={styles.sectionLead}>
          保留最近一次任务的核心摘要，方便在工作台页直接判断风险级别、威胁数量与压降收益。
        </p>
      </div>

      {!result ? (
        <div className={styles.emptyState}>
          <strong>等待首个完成任务</strong>
          <p>任务完成后，这里会显示风险标签、威胁数量、带宽压降和处理耗时。</p>
        </div>
      ) : (
        <>
          <div className={styles.snapshotGrid}>
            <article className={styles.snapshotCard}>
              <span>首要标签</span>
              <strong>{primaryLabel}</strong>
            </article>
            <article className={styles.snapshotCard}>
              <span>威胁数量</span>
              <strong>{threatCount}</strong>
            </article>
            <article className={styles.snapshotCard}>
              <span>带宽压降</span>
              <strong>{bandwidthSaved}</strong>
            </article>
            <article className={styles.snapshotCard}>
              <span>处理耗时</span>
              <strong>{processingTime}</strong>
            </article>
          </div>

          <div className={styles.snapshotMeta}>
            <span>任务编号 {result.meta.task_id}</span>
            <span>总流量 {result.statistics.total_flows}</span>
            <span>输出目标 威胁档案</span>
          </div>
        </>
      )}
    </section>
  )
}
