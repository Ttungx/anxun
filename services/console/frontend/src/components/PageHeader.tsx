import type { ReactNode } from 'react'
import styles from './PageHeader.module.css'

type PageHeaderProps = {
  eyebrow: string
  title: string
  detail: string
  statusLabel: string
  statusDetail: string
  actions?: ReactNode
}

export function PageHeader({
  eyebrow,
  title,
  detail,
  statusLabel,
  statusDetail,
  actions,
}: PageHeaderProps) {
  return (
    <header className={styles.header} data-testid="page-header">
      <div className={styles.copy}>
        <span className={styles.eyebrow}>{eyebrow}</span>
        <div className={styles.titleBlock}>
          <h1 className={styles.title}>{title}</h1>
          <p className={styles.detail}>{detail}</p>
        </div>
      </div>

      <div className={styles.meta}>
        <div className={styles.statusCard} aria-label="页面状态">
          <span className={styles.statusEyebrow}>Status</span>
          <strong className={styles.statusLabel}>{statusLabel}</strong>
          <span className={styles.statusDetail}>{statusDetail}</span>
        </div>

        {actions ? <div className={styles.actions}>{actions}</div> : null}
      </div>
    </header>
  )
}
