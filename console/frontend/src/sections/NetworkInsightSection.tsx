import type { NetworkAnalysisResult } from '../types/api'
import { formatConsoleTimestamp, joinClassNames } from '../lib/ui'
import styles from './OverviewSections.module.css'

type NetworkInsightSectionProps = {
  className?: string
  networkAnalysis: NetworkAnalysisResult | null
  networkAnalysisError: string | null
  networkAnalyzeBusy: boolean
  networkScope: 'all' | 'selected'
  hasSelectedEdge: boolean
  onToggleScope: () => void
  onNetworkAnalyze: () => void | Promise<void>
}

export function NetworkInsightSection({
  className,
  networkAnalysis,
  networkAnalysisError,
  networkAnalyzeBusy,
  networkScope,
  hasSelectedEdge,
  onToggleScope,
  onNetworkAnalyze,
}: NetworkInsightSectionProps) {
  return (
    <section
      className={joinClassNames(styles.section, className)}
      data-section-block="true"
      aria-labelledby="overview-network-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Network Analysis</span>
        <div className={styles.sectionTitleRow}>
          <h2 id="overview-network-title" className={styles.sectionTitle}>
            全网综合研判
          </h2>
          <span className={styles.sectionMeta}>
            {networkScope === 'selected' ? '当前范围: 单节点' : '当前范围: 全网'}
          </span>
        </div>
        <p className={styles.sectionLead}>
          继续保留全网态势研判能力，但把它放到独立 summary section 中，避免和工作台表单混在同一阅读流里。
        </p>
      </div>

      <div className={styles.actionRow}>
        <button
          type="button"
          className={styles.secondaryAction}
          onClick={onToggleScope}
          disabled={!hasSelectedEdge}
        >
          {networkScope === 'selected' ? '分析全部 edge' : '仅分析当前 edge'}
        </button>
        <button
          type="button"
          className={styles.secondaryAction}
          onClick={() => {
            void onNetworkAnalyze()
          }}
          disabled={networkAnalyzeBusy}
        >
          {networkAnalyzeBusy ? '全网研判中...' : '触发网络研判'}
        </button>
      </div>

      {networkAnalysisError && <div className={styles.emptyState}>{networkAnalysisError}</div>}
      {!networkAnalysis && !networkAnalysisError && (
        <div className={styles.emptyState}>手动触发后将在这里显示综合研判结果。</div>
      )}
      {networkAnalysis && (
        <>
          <div className={styles.summaryMetrics}>
            <div className={styles.metricTile}>
              <span>Edge 总数</span>
              <strong>{networkAnalysis.summary.edge_count}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>告警节点</span>
              <strong>{networkAnalysis.summary.edges_with_alerts}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>威胁总数</span>
              <strong>{networkAnalysis.summary.total_threats}</strong>
            </div>
          </div>

          <div className={styles.reportSummary}>
            <strong>{networkAnalysis.summary.recommended_action}</strong>
            <span>最高风险 edge: {networkAnalysis.summary.highest_risk_edge}</span>
            <span>生成时间 {formatConsoleTimestamp(networkAnalysis.generated_at)}</span>
          </div>

          <div className={styles.networkEdgeGrid}>
            {networkAnalysis.edges.map((edge) => (
              <article key={edge.edge_id} className={styles.networkEdgeCard}>
                <strong>{edge.display_name}</strong>
                <span>风险 {edge.risk_level}</span>
                <span>威胁 {edge.threat_count}</span>
                <span>时间 {formatConsoleTimestamp(edge.generated_at)}</span>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
