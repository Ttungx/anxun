import { formatConsoleTimestamp, joinClassNames } from '../lib/ui'
import type { ObservabilitySummary } from '../types/api'
import styles from './OverviewSections.module.css'

type ObservabilitySectionProps = {
  className?: string
  summary: ObservabilitySummary | null
  isLoading: boolean
  error: string | null
}

function sumValues(values: Record<string, number>): number {
  return Object.values(values).reduce((total, value) => total + value, 0)
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

function formatLatency(value: number | null): string {
  return value === null ? '未记录' : `${value}ms`
}

function topEntries(values: Record<string, number>, limit = 3): Array<[string, number]> {
  return Object.entries(values)
    .sort((left, right) => right[1] - left[1] || left[0].localeCompare(right[0]))
    .slice(0, limit)
}

export function ObservabilitySection({
  className,
  summary,
  isLoading,
  error,
}: ObservabilitySectionProps) {
  const caseTotal = summary ? sumValues(summary.case_count_by_status) : 0
  const actionTotal = summary ? sumValues(summary.action_count_by_status) : 0
  const queuedReviews = summary?.case_count_by_status.needs_human_review ?? 0
  const eventTotal = summary ? sumValues(summary.timeline_event_count_by_type) : 0
  const topTimelineEvents = summary ? topEntries(summary.timeline_event_count_by_type) : []

  return (
    <section
      className={joinClassNames(styles.section, className)}
      data-section-block="true"
      aria-labelledby="overview-observability-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>P6 Observability</span>
        <div className={styles.sectionTitleRow}>
          <h2 id="overview-observability-title" className={styles.sectionTitle}>
            P6 观测摘要
          </h2>
          <span className={styles.sectionMeta}>
            {summary ? `生成时间 ${formatConsoleTimestamp(summary.generated_at)}` : '等待 central-agent'}
          </span>
        </div>
        <p className={styles.sectionLead}>
          汇总 central-agent 的案件、协同事件、动作状态和复核延迟，用于压测、答辩演示和运行稳定性巡检。
        </p>
      </div>

      {isLoading && <div className={styles.emptyState}>观测摘要加载中...</div>}
      {!isLoading && error && <div className={styles.emptyState}>{error}</div>}
      {!isLoading && !error && !summary && (
        <div className={styles.emptyState}>等待 central-agent 返回观测摘要。</div>
      )}

      {!isLoading && !error && summary && (
        <>
          <div className={styles.summaryMetrics}>
            <div className={styles.metricTile}>
              <span>案件总数</span>
              <strong>{caseTotal}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>待人工复核</span>
              <strong>{queuedReviews}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>协同事件</span>
              <strong>{eventTotal}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>动作记录</span>
              <strong>{actionTotal}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>动作失败率</span>
              <strong>{formatPercent(summary.action_failure_rate)}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>平均复核延迟</span>
              <strong>{formatLatency(summary.review_decision_latency_ms_avg)}</strong>
            </div>
          </div>

          <div className={styles.activityList} aria-label="observability-top-events">
            {topTimelineEvents.length === 0 ? (
              <div className={styles.emptyState}>暂无 timeline 事件计数。</div>
            ) : (
              topTimelineEvents.map(([entryType, count]) => (
                <article key={entryType} className={styles.activityItem}>
                  <div className={styles.activityTop}>
                    <strong className={styles.activityTitle}>{entryType}</strong>
                    <span className={styles.activityTime}>{count}</span>
                  </div>
                  <div className={styles.activityMeta}>timeline event count</div>
                </article>
              ))
            )}
          </div>
        </>
      )}
    </section>
  )
}
