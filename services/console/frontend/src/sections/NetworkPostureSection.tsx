import { DetectionDetails } from '../components/DetectionDetails'
import { sumNetworkPosture, type NetworkPostureRow } from '../lib/network-posture'
import { joinClassNames } from '../lib/ui'
import styles from './NetworkPostureSection.module.css'

type NetworkPostureSectionProps = {
  rows: NetworkPostureRow[]
  loading: boolean
  error: string | null
  className?: string
}

function riskToneClass(riskLevel: string, hasAlert: boolean): string {
  if (!hasAlert) return styles.toneCalm
  const normalized = riskLevel.toLowerCase()
  if (normalized === 'high' || normalized === 'critical') return styles.toneHigh
  if (normalized === 'medium') return styles.toneMedium
  return styles.toneLow
}

export function NetworkPostureSection({
  rows,
  loading,
  error,
  className,
}: NetworkPostureSectionProps) {
  const summary = sumNetworkPosture(rows)

  return (
    <section
      className={joinClassNames(styles.section, className)}
      data-section-block="true"
      aria-labelledby="network-posture-title"
    >
      <div className={styles.sectionHeader}>
        <span className={styles.eyebrow}>Network Posture</span>
        <div className={styles.sectionTitleRow}>
          <h2 id="network-posture-title" className={styles.sectionTitle}>
            全网态势总览
          </h2>
        </div>
        <p className={styles.sectionLead}>
          汇总所有 edge 的最新检测结果，一眼看清谁被感染、感染了什么。每个节点默认展开威胁与事件明细。
        </p>
      </div>

      {loading && <div className={styles.emptyState}>全网态势加载中...</div>}
      {!loading && error && <div className={styles.emptyState}>{error}</div>}
      {!loading && !error && rows.length === 0 && (
        <div className={styles.emptyState}>
          <strong>暂无 edge 态势</strong>
          <p>等待 edge 上报检测结果后，这里会按节点展示威胁与感染主机。</p>
        </div>
      )}

      {!loading && !error && rows.length > 0 && (
        <>
          <div className={styles.summaryBand}>
            <div className={styles.summaryTile}>
              <span>在线 edge</span>
              <strong>{summary.edgeCount}</strong>
            </div>
            <div className={styles.summaryTile}>
              <span>告警节点</span>
              <strong>{summary.alertedEdgeCount}</strong>
            </div>
            <div className={styles.summaryTile}>
              <span>全网威胁</span>
              <strong>{summary.totalThreats}</strong>
            </div>
            <div className={styles.summaryTile}>
              <span>感染主机</span>
              <strong>{summary.totalInfectedHosts}</strong>
            </div>
          </div>

          <div className={styles.edgeGrid}>
            {rows.map((row) => {
              const hasAlert = row.threatCount > 0 || row.incidentCount > 0
              const report = row.latestReport?.report ?? null
              return (
                <article
                  key={row.edgeId}
                  className={joinClassNames(styles.edgeCard, riskToneClass(row.riskLevel, hasAlert))}
                  data-edge-id={row.edgeId}
                >
                  <header className={styles.edgeHeader}>
                    <div className={styles.edgeIdentity}>
                      <strong className={styles.edgeName}>{row.displayName}</strong>
                      <span className={styles.edgeMeta}>{row.edgeId}</span>
                    </div>
                    <span className={styles.riskBadge}>
                      {hasAlert ? `风险 ${row.riskLevel}` : '未检出威胁'}
                    </span>
                  </header>

                  <div className={styles.edgeMetrics}>
                    <div className={styles.metricCell}>
                      <span>首要标签</span>
                      <strong>{row.primaryLabel}</strong>
                    </div>
                    <div className={styles.metricCell}>
                      <span>威胁流数</span>
                      <strong>{row.threatCount}</strong>
                    </div>
                    <div className={styles.metricCell}>
                      <span>事件数</span>
                      <strong>{row.incidentCount}</strong>
                    </div>
                    <div className={styles.metricCell}>
                      <span>感染主机</span>
                      <strong>{row.infectedHosts.length} 台</strong>
                    </div>
                  </div>

                  {row.infectedHosts.length > 0 && (
                    <div className={styles.hostRow}>
                      <span className={styles.hostLabel}>感染源 IP</span>
                      <div className={styles.hostChips}>
                        {row.infectedHosts.map((host) => (
                          <span key={host} className={styles.hostChip}>{host}</span>
                        ))}
                      </div>
                    </div>
                  )}

                  {report ? (
                    <DetectionDetails
                      threats={report.threats}
                      incidents={report.incidents}
                      threatCount={row.threatCount}
                      emptyHint={{ title: '该节点无异常', detail: '本次未检测到威胁。' }}
                    />
                  ) : (
                    <div className={styles.noReport}>该节点暂无可展开的威胁明细。</div>
                  )}
                </article>
              )
            })}
          </div>
        </>
      )}
    </section>
  )
}
