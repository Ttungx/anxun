import { buildOverviewViewModel } from '../lib/view-models'
import styles from '../App.module.css'

type WorkflowChainProps = {
  items: ReturnType<typeof buildOverviewViewModel>['pipeline']
}

export function WorkflowChain({ items }: WorkflowChainProps) {
  const hasFailedItem = items.some((item) => item.state === 'failed')
  const currentStage =
    hasFailedItem
      ? 'failed'
      : items.find((item) => item.state === 'active' || item.state === 'stalled')?.id ?? 'pending'

  return (
    <section className={styles.panel} aria-label="workflow-panel" data-stage={currentStage}>
      <div className={styles.panelHeader}>
        <h3>检测链路</h3>
      </div>

      <div className={styles.chainList}>
        {items.map((item, index) => {
          const active = item.state === 'active' || item.state === 'stalled'
          const failed = item.state === 'failed'

          return (
            <article
              key={item.id}
              className={`${styles.chainItem} ${active || failed ? styles.chainItemActive : ''}`}
              aria-label={
                failed
                  ? 'workflow-failed'
                  : item.id === 'pending'
                    ? 'workflow-pending'
                    : `workflow-${item.id}`
              }
              aria-current={active ? 'step' : undefined}
              data-state={item.state}
            >
              <span className={styles.chainIndex}>{String(index + 1).padStart(2, '0')}</span>
              <div>
                <strong>{item.label}</strong>
                <p>{item.detail}</p>
              </div>
            </article>
          )
        })}
      </div>
    </section>
  )
}
