import { TaskSummary } from '../components/TaskSummary'
import { WorkflowChain } from '../components/WorkflowChain'
import { formatConsoleTimestamp, joinClassNames } from '../lib/ui'
import { buildConsoleViewModel, buildOverviewViewModel } from '../lib/view-models'
import type { EdgeLatestReport, EdgeReportHistoryItem, PipelineStage } from '../types/api'
import styles from './OverviewSections.module.css'

type RecentActivitySectionProps = {
  className?: string
  stateLabel: string
  stage: PipelineStage
  stageLabel: string
  stageDetail: string
  heroMetrics: ReturnType<typeof buildConsoleViewModel>['heroMetrics']
  pipelineItems: ReturnType<typeof buildOverviewViewModel>['pipeline']
  selectedEdgeReport: EdgeLatestReport | null
  edgeReports: EdgeReportHistoryItem[]
}

export function RecentActivitySection({
  className,
  stateLabel,
  stage,
  stageLabel,
  stageDetail,
  heroMetrics,
  pipelineItems,
  selectedEdgeReport,
  edgeReports,
}: RecentActivitySectionProps) {
  const reportItems = edgeReports
    .filter((report) => report.report_id !== selectedEdgeReport?.report_id)
    .slice(0, 3)

  return (
    <section
      className={joinClassNames(styles.section, className)}
      data-section-block="true"
      aria-labelledby="overview-activity-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Recent Activity</span>
        <div className={styles.sectionTitleRow}>
          <h2 id="overview-activity-title" className={styles.sectionTitle}>
            最近活动
          </h2>
          <span className={styles.sectionMeta}>
            {reportItems.length > 0 ? `${reportItems.length} 条最近归档` : '等待新归档'}
          </span>
        </div>
        <p className={styles.sectionLead}>
          把当前任务链路与最近归档入口并置展示，保持 overview 的摘要节奏，同时给后续工作台/归档页切换提供上下文。
        </p>
      </div>

      <div className={styles.activityGrid}>
        <WorkflowChain items={pipelineItems} activeStage={stage} />
        <TaskSummary
          stateLabel={stateLabel}
          stageLabel={stageLabel}
          stageDetail={stageDetail}
          metrics={heroMetrics}
        />
      </div>

      <div className={styles.activityList}>
        {selectedEdgeReport ? (
          <article className={styles.activityItem}>
            <div className={styles.activityTop}>
              <strong className={styles.activityTitle}>当前选中归档</strong>
              <span className={styles.activityTime}>
                {formatConsoleTimestamp(selectedEdgeReport.generated_at)}
              </span>
            </div>
            <div className={styles.activityMeta}>{selectedEdgeReport.summary.headline}</div>
            <div className={styles.activityMeta}>
              风险 {selectedEdgeReport.summary.risk_level} · 威胁 {selectedEdgeReport.summary.threat_count} · 压降{' '}
              {selectedEdgeReport.summary.bandwidth_saved_percent.toFixed(1)}%
            </div>
          </article>
        ) : null}

        {reportItems.length === 0 && !selectedEdgeReport ? (
          <div className={styles.emptyState}>最近任务与归档将在首个检测完成后出现在这里。</div>
        ) : null}

        {reportItems.map((report) => (
          <article key={report.report_id} className={styles.activityItem}>
            <div className={styles.activityTop}>
              <strong className={styles.activityTitle}>{report.edge_id}</strong>
              <span className={styles.activityTime}>{formatConsoleTimestamp(report.generated_at)}</span>
            </div>
            <div className={styles.activityMeta}>{report.summary.headline}</div>
            <div className={styles.activityMeta}>
              风险 {report.summary.risk_level} · 威胁 {report.summary.threat_count} · 历史报告 {edgeReports.length}
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
