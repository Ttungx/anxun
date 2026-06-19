import styles from '../App.module.css'

export type AppSection = 'theater' | 'overview' | 'workspace' | 'archive'

type SidebarNavProps = {
  activeSection: AppSection
  onSelectSection: (section: AppSection) => void
  statusLabel: string
}

const ITEMS: Array<{ id: AppSection; label: string; note: string }> = [
  { id: 'theater', label: '协同态势', note: '拓扑态势与研判问答' },
  { id: 'overview', label: '系统总览', note: '平台态势与最近活动' },
  { id: 'workspace', label: '检测工作台', note: '样本提交与阶段跟踪' },
  { id: 'archive', label: '威胁归档', note: '归档阅读与案件复核' },
]

export function SidebarNav({ activeSection, onSelectSection, statusLabel }: SidebarNavProps) {
  return (
    <aside className={styles.sidebar}>
      <div className={styles.brandBlock}>
        <h1 className={styles.brandTitle}>探微控制台</h1>
        <p className={styles.brandText}>Operations / Overview / Workspace / Archive</p>
      </div>

      <nav className={styles.nav} aria-label="主导航">
        {ITEMS.map((item) => {
          const active = item.id === activeSection

          return (
            <button
              key={item.id}
              type="button"
              className={`${styles.navItem} ${active ? styles.navItemActive : ''}`}
              aria-label={item.label}
              aria-current={active ? 'page' : undefined}
              onClick={() => onSelectSection(item.id)}
            >
              <span className={styles.navLabel}>{item.label}</span>
              <span className={styles.navNote}>{item.note}</span>
            </button>
          )
        })}
      </nav>

      <div className={styles.sidebarFooter}>
        <span className={styles.sidebarBadge}>运行状态</span>
        <strong className={styles.sidebarValue}>{statusLabel}</strong>
        <span className={styles.navNote}>仅保留一级导航，页面说明由页头统一承接。</span>
      </div>
    </aside>
  )
}
