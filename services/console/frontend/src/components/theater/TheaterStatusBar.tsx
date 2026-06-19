import styles from './TheaterStatusBar.module.css'

type TheaterStatusBarProps = {
  onlineEdges: number
  activeTasks: number
  totalThreats: number
  timestamp: string
}

export function TheaterStatusBar({
  onlineEdges,
  activeTasks,
  totalThreats,
  timestamp,
}: TheaterStatusBarProps) {
  return (
    <section className={styles.bar} aria-label="operations status">
      <div className={styles.brand}>
        <span className={styles.statusDot} aria-hidden="true" />
        <div>
          <strong className={styles.brandName}>探微协同态势</strong>
          <span>Edge Evidence Operations</span>
        </div>
      </div>

      <div className={styles.metrics}>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>在线 Edge</span>
          <strong>{onlineEdges}</strong>
        </span>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>活跃任务</span>
          <strong>{activeTasks}</strong>
        </span>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>威胁信号</span>
          <strong>{totalThreats}</strong>
        </span>
        <time className={styles.clock}>{timestamp}</time>
      </div>
    </section>
  )
}
