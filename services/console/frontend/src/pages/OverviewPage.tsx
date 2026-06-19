import { EdgeInventorySection } from '../sections/EdgeInventorySection'
import { NetworkInsightSection } from '../sections/NetworkInsightSection'
import { ObservabilitySection } from '../sections/ObservabilitySection'
import { RecentActivitySection } from '../sections/RecentActivitySection'
import { buildConsoleViewModel, buildOverviewViewModel } from '../lib/view-models'
import type {
  ActiveTaskSummary,
  EdgeLatestReport,
  EdgeReportHistoryItem,
  EdgeSummary,
  NetworkAnalysisResult,
  ObservabilitySummary,
} from '../types/api'
import styles from './OverviewPage.module.css'

type OverviewPageProps = {
  hero: {
    stateLabel: string
    stageLabel: string
    stageDetail: string
    heroMetrics: ReturnType<typeof buildConsoleViewModel>['heroMetrics']
    networkScope: 'all' | 'selected'
  }
  edgeInventory: {
    edges: EdgeSummary[]
    edgesLoading: boolean
    edgesError: string | null
    selectedEdgeId: string | null
    selectedEdgeReport: EdgeLatestReport | null
    edgeReports: EdgeReportHistoryItem[]
    edgeReportLoading: boolean
    edgeReportsLoading: boolean
    edgeReportError: string | null
    edgeReportsError: string | null
    edgeAnalyzeBusy: boolean
    onSelectEdge: (edgeId: string) => void
    onEdgeAnalyze: () => void | Promise<void>
  }
  networkInsight: {
    networkAnalysis: NetworkAnalysisResult | null
    networkAnalysisError: string | null
    networkAnalyzeBusy: boolean
    networkScope: 'all' | 'selected'
    hasSelectedEdge: boolean
    onToggleNetworkScope: () => void
    onNetworkAnalyze: () => void | Promise<void>
  }
  observability: {
    summary: ObservabilitySummary | null
    isLoading: boolean
    error: string | null
  }
  recentActivity: {
    activeTask: ActiveTaskSummary | null
    status: string
    stageLabel: string
    stageDetail: string
    stageProgress: number
    overallProgress: number
    stageCounters: Record<string, number>
    message: string
    lastProgressAt?: string | null
    streamHealth: Array<{ label: string; value: string }>
    pipelineItems: ReturnType<typeof buildOverviewViewModel>['pipeline']
    selectedEdgeReport: EdgeLatestReport | null
    edgeReports: EdgeReportHistoryItem[]
  }
}

export function OverviewPage({
  hero,
  edgeInventory,
  networkInsight,
  observability,
  recentActivity,
}: OverviewPageProps) {
  const metrics = [
    ...hero.heroMetrics,
    {
      label: '当前阶段',
      value: hero.stageLabel,
      hint: hero.stageDetail,
    },
  ]

  return (
    <div className={styles.page}>
      <section className={styles.hero} data-section-block="true">
        <div className={styles.heroTop}>
          <div>
            <span className={styles.eyebrow}>Platform Summary</span>
            <h2 className={styles.heroTitle}>平台摘要</h2>
            <p className={styles.heroLead}>
              聚焦平台态势、节点健康与最近活动，减少和全局页头重复的标题信息，把第一屏留给判断全局状态最有用的摘要。
            </p>
          </div>
          <div className={styles.heroActions}>
            <span className={styles.badge}>{hero.stateLabel}</span>
            <span className={styles.badge}>
              {hero.networkScope === 'selected' ? '单节点范围' : '全网范围'}
            </span>
          </div>
        </div>

        <div className={styles.heroMetrics}>
          {metrics.map((metric) => (
            <article key={metric.label} className={styles.metricCard}>
              <span className={styles.metricLabel}>{metric.label}</span>
              <strong className={styles.metricValue}>{metric.value}</strong>
              <span className={styles.metricHint}>
                {'hint' in metric ? metric.hint : hero.stageDetail}
              </span>
            </article>
          ))}
        </div>
      </section>

      <div className={styles.contentGrid}>
        <EdgeInventorySection {...edgeInventory} />

        <NetworkInsightSection
          networkAnalysis={networkInsight.networkAnalysis}
          networkAnalysisError={networkInsight.networkAnalysisError}
          networkAnalyzeBusy={networkInsight.networkAnalyzeBusy}
          networkScope={networkInsight.networkScope}
          hasSelectedEdge={networkInsight.hasSelectedEdge}
          onToggleScope={networkInsight.onToggleNetworkScope}
          onNetworkAnalyze={networkInsight.onNetworkAnalyze}
        />

        <ObservabilitySection
          className={styles.spanBoth}
          summary={observability.summary}
          isLoading={observability.isLoading}
          error={observability.error}
        />

        <RecentActivitySection
          className={styles.spanBoth}
          activeTask={recentActivity.activeTask}
          status={recentActivity.status}
          stageLabel={recentActivity.stageLabel}
          stageDetail={recentActivity.stageDetail}
          stageProgress={recentActivity.stageProgress}
          overallProgress={recentActivity.overallProgress}
          stageCounters={recentActivity.stageCounters}
          message={recentActivity.message}
          lastProgressAt={recentActivity.lastProgressAt}
          streamHealth={recentActivity.streamHealth}
          pipelineItems={recentActivity.pipelineItems}
          selectedEdgeReport={recentActivity.selectedEdgeReport}
          edgeReports={recentActivity.edgeReports}
        />
      </div>
    </div>
  )
}
