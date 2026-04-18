import type { EdgeLatestReport, EdgeReportHistoryItem, EdgeSummary } from '../types/api'
import { formatConsoleTimestamp, joinClassNames } from '../lib/ui'
import styles from './OverviewSections.module.css'

type EdgeInventorySectionProps = {
  className?: string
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

export function EdgeInventorySection({
  className,
  edges,
  edgesLoading,
  edgesError,
  selectedEdgeId,
  selectedEdgeReport,
  edgeReports,
  edgeReportLoading,
  edgeReportsLoading,
  edgeReportError,
  edgeReportsError,
  edgeAnalyzeBusy,
  onSelectEdge,
  onEdgeAnalyze,
}: EdgeInventorySectionProps) {
  const activeEdge = edges.find((edge) => edge.edge_id === selectedEdgeId) ?? null

  return (
    <section
      className={joinClassNames(styles.section, className)}
      data-section-block="true"
      aria-labelledby="overview-edge-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Edge Inventory</span>
        <div className={styles.sectionTitleRow}>
          <h2 id="overview-edge-title" className={styles.sectionTitle}>
            边缘节点列表
          </h2>
          <span className={styles.sectionMeta}>
            {edgesLoading ? '同步中' : `${edges.length} 个节点`}
          </span>
        </div>
        <p className={styles.sectionLead}>
          保留 edge 在线态势与最近上报概览，作为跨页面共享上下文，但不再把整块控制面常驻到所有页面。
        </p>
      </div>

      <div className={styles.insightGrid}>
        <div className={styles.edgeList}>
          {edgesLoading && <div className={styles.emptyState}>正在加载 edge 列表...</div>}
          {!edgesLoading && edgesError && <div className={styles.emptyState}>{edgesError}</div>}
          {!edgesLoading &&
            !edgesError &&
            edges.map((edge) => {
              const active = edge.edge_id === selectedEdgeId

              return (
                <button
                  key={edge.edge_id}
                  type="button"
                  className={joinClassNames(
                    styles.edgeCard,
                    active ? styles.edgeCardActive : undefined,
                  )}
                  aria-label={`选择 ${edge.display_name}`}
                  onClick={() => onSelectEdge(edge.edge_id)}
                >
                  <div className={styles.edgeCardTop}>
                    <strong>{edge.display_name}</strong>
                    <span className={styles.badge}>{edge.status}</span>
                  </div>
                  <div className={styles.edgeMetaRow}>
                    <span>{edge.location}</span>
                    <span className={joinClassNames(styles.badge, styles.riskBadge)} data-level={edge.risk_level}>
                      风险 {edge.risk_level}
                    </span>
                  </div>
                  <span>威胁 {edge.threat_count}</span>
                  <span className={styles.muted}>
                    最新上报 {formatConsoleTimestamp(edge.last_reported_at)}
                  </span>
                </button>
              )
            })}
        </div>

        <div className={styles.insightCard}>
          <div className={styles.sectionHeader}>
            <span className={styles.eyebrow}>Selected Edge</span>
            <div className={styles.sectionTitleRow}>
              <h3 className={styles.sectionTitle}>最新情报</h3>
              <span className={styles.sectionMeta}>
                {selectedEdgeReport ? `历史归档 ${edgeReports.length}` : '等待选择'}
              </span>
            </div>
          </div>

          <div className={styles.summaryMetrics}>
            <div className={styles.metricTile}>
              <span>当前选择</span>
              <strong>{activeEdge?.display_name ?? '未选择 edge'}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>风险等级</span>
              <strong>{selectedEdgeReport?.summary.risk_level ?? activeEdge?.risk_level ?? '暂无'}</strong>
            </div>
            <div className={styles.metricTile}>
              <span>威胁数量</span>
              <strong>{selectedEdgeReport?.summary.threat_count ?? activeEdge?.threat_count ?? 0}</strong>
            </div>
          </div>

          <div className={styles.actionRow}>
            <button
              type="button"
              className={styles.primaryAction}
              onClick={() => {
                void onEdgeAnalyze()
              }}
              disabled={!selectedEdgeId || edgeAnalyzeBusy}
            >
              {edgeAnalyzeBusy ? '单 edge 分析中...' : '触发单 edge 分析'}
            </button>
          </div>

          {edgeReportLoading && <div className={styles.emptyState}>最新情报加载中...</div>}
          {!edgeReportLoading && edgeReportsLoading && (
            <div className={styles.emptyState}>历史报告加载中...</div>
          )}
          {edgeReportError && <div className={styles.emptyState}>{edgeReportError}</div>}
          {edgeReportsError && <div className={styles.emptyState}>{edgeReportsError}</div>}
          {selectedEdgeReport && !edgeReportLoading && (
            <div className={styles.reportSummary}>
              <strong>{selectedEdgeReport.summary.headline}</strong>
              <span>生成时间 {formatConsoleTimestamp(selectedEdgeReport.generated_at)}</span>
              <span>带宽压降 {selectedEdgeReport.summary.bandwidth_saved_percent.toFixed(1)}%</span>
              <span>
                处理耗时 {(selectedEdgeReport.report.meta.processing_time_ms / 1000).toFixed(2)}s
              </span>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
