import type { ActiveTaskSummary, ObservabilitySummary } from '../../types/api'
import styles from './TheaterTimeline.module.css'

type TheaterTimelineProps = {
  activeTasks: ActiveTaskSummary[]
  observability: ObservabilitySummary | null
}

const LANES = ['边缘接入', '证据同步', '中心复核', '动作通道']

export function TheaterTimeline({ activeTasks, observability }: TheaterTimelineProps) {
  const reviewEvents = observability?.timeline_event_count_by_agent_role.review ?? 0
  const latestTask = activeTasks[0] ?? null

  return (
    <section className={styles.panel} aria-labelledby="theater-timeline-title">
      <div className={styles.header}>
        <span>协同事件流</span>
        <h2 id="theater-timeline-title">协同事件流</h2>
        <p>按链路阶段聚合边缘任务、证据同步、中心复核与动作下发。</p>
      </div>
      <div className={styles.table}>
        <div className={styles.tableHead}>
          <span>通道</span>
          <span>当前信号</span>
          <span>载荷摘要</span>
          <span>状态</span>
        </div>
        {LANES.map((lane, index) => (
          <article key={lane} className={styles.lane}>
            <h3>{lane}</h3>
            <div className={styles.events}>
              <div className={styles.event}>
                <strong>
                  {latestTask
                    ? index >= 2
                      ? '复核检查点'
                      : latestTask.stage
                    : index >= 2
                      ? '复核待命'
                      : '待命'}
                </strong>
                <span>
                  {latestTask
                    ? latestTask.filename || latestTask.task_id
                    : index >= 2
                      ? `已索引 ${reviewEvents} 条复核事件`
                      : '等待样本分配'}
                </span>
                <small>{latestTask ? `${latestTask.overall_progress}% / ${latestTask.status}` : '就绪'}</small>
              </div>
            </div>
          </article>
        ))}
      </div>
    </section>
  )
}
