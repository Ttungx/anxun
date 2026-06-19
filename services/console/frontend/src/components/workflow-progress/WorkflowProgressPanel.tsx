import styles from './WorkflowProgressPanel.module.css'
import type { EdgeNodeStatus } from './workflowProgress'

type SummaryCard = {
  label: string
  value: string
}

type StageCard = {
  id: string
  label: string
  status: 'done' | 'active' | 'queued' | 'stalled' | 'failed'
  progress: number
  metrics?: string[]
  detail?: string
}

type ClusterNodeCard = {
  kind: 'cluster'
  label: string
  meta: string
}

type EdgeNodeCard = {
  kind: 'edge'
  label: string
  status: EdgeNodeStatus
  progressMode: 'status-only' | 'live'
  progress?: number | null
}

type CentralNodeCard = {
  kind: 'central'
  label: string
  statusLabel: string
  tone?: 'queued' | 'active' | 'done' | 'failed'
}

export type WorkflowProgressPanelProps = {
  summaryCards: SummaryCard[]
  stageCards: StageCard[]
  nodeCards: Array<ClusterNodeCard | EdgeNodeCard | CentralNodeCard>
}

function formatStatusLabel(status: EdgeNodeCard['status']) {
  if (status === 'partial') return '部分失败'
  if (status === 'done') return '完成'
  if (status === 'waiting') return '等待同步'
  if (status === 'unknown') return '状态未知'
  if (status === 'active') return '执行中'
  if (status === 'slow') return '缓慢'
  if (status === 'stalled') return '停滞'
  if (status === 'failed') return '失败'
  return '待命'
}

function resolveEdgeTone(status: EdgeNodeCard['status']) {
  if (status === 'waiting' || status === 'pending') return 'queued'
  return status
}

export function WorkflowProgressPanel({
  summaryCards,
  stageCards,
  nodeCards,
}: WorkflowProgressPanelProps) {
  return (
    <section className={styles.panel} aria-label="workflow-progress-panel">
      <div className={styles.summaryGrid}>
        {summaryCards.map((card) => (
          <article key={card.label} className={styles.summaryCard}>
            <span>{card.label}</span>
            <strong>{card.label === '当前阶段' ? `阶段 ${card.value}` : card.value}</strong>
          </article>
        ))}
      </div>

      <div className={styles.contentGrid}>
        <section className={styles.stageColumn} aria-label="stage-progress-column">
          {stageCards.map((card) => (
            <article
              key={card.id}
              className={styles.stageCard}
              data-status={card.status}
            >
              <div className={styles.stageHeader}>
                <strong>{card.label}</strong>
                <span>{card.progress}%</span>
              </div>
              <div className={styles.progressTrack} aria-hidden="true">
                <div
                  className={styles.progressFill}
                  style={{ width: `${Math.max(0, Math.min(100, card.progress))}%` }}
                />
              </div>
              {card.metrics && card.metrics.length > 0 ? (
                <div className={styles.metricRow}>
                  {card.metrics.map((metric) => (
                    <span key={`${card.id}-${metric}`}>{metric}</span>
                  ))}
                </div>
              ) : null}
              {card.detail ? <p>{card.detail}</p> : null}
            </article>
          ))}
        </section>

        <section className={styles.nodeLane} aria-label="node-progress-lane">
          {nodeCards.map((card) => {
            if (card.kind === 'cluster') {
              return (
                <article key={`${card.kind}-${card.label}`} className={styles.clusterCard}>
                  <strong>{card.label}</strong>
                  <span>{card.meta}</span>
                </article>
              )
            }

            if (card.kind === 'central') {
              return (
                <article
                  key={`${card.kind}-${card.label}`}
                  className={styles.nodeCard}
                  data-tone={card.tone ?? 'queued'}
                >
                  <div className={styles.nodeHeader}>
                    <strong>{card.label}</strong>
                    <span>{card.statusLabel}</span>
                  </div>
                </article>
              )
            }

            return (
              <article
                key={`${card.kind}-${card.label}`}
                className={styles.nodeCard}
                data-tone={resolveEdgeTone(card.status)}
              >
                <div className={styles.nodeHeader}>
                  <strong>{card.label}</strong>
                  <span>{formatStatusLabel(card.status)}</span>
                </div>
                {card.progressMode === 'live' && typeof card.progress === 'number' ? (
                  <div className={styles.progressTrack} aria-hidden="true">
                    <div
                      className={styles.progressFill}
                      style={{ width: `${Math.max(0, Math.min(100, card.progress))}%` }}
                    />
                  </div>
                ) : (
                  <div className={styles.nodeHint}>仅展示状态，不占用实时进度条</div>
                )}
              </article>
            )
          })}
        </section>
      </div>
    </section>
  )
}
