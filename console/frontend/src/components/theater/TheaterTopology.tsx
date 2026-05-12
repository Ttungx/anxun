import type { ActiveTaskSummary, EdgeSummary } from '../../types/api'
import styles from './TheaterTopology.module.css'

type TheaterTopologyProps = {
  edges: EdgeSummary[]
  activeTasks: ActiveTaskSummary[]
}

const EDGE_W = 190
const EDGE_H = 84
const CENTRAL_W = 210
const CENTRAL_H = 96
const SERVICE_W = 170
const SERVICE_H = 84

const EDGE_SLOTS = [
  { x: 50, y: 50 },
  { x: 50, y: 240 },
  { x: 50, y: 430 },
]

const CENTRAL_SLOT = { x: 480, y: 230 }

const SERVICE_SLOTS = [
  { x: 900, y: 120 },
  { x: 900, y: 400 },
]

function riskTone(riskLevel: string): string {
  if (riskLevel === 'high' || riskLevel === 'critical') return styles.high
  if (riskLevel === 'medium') return styles.medium
  if (riskLevel === 'low') return styles.low
  return styles.unknown
}

export function TheaterTopology({ edges, activeTasks }: TheaterTopologyProps) {
  const visibleEdges = edges.slice(0, 3)
  const activeByEdge = new Map<string, { count: number; progress: number; stage: string }>()
  for (const task of activeTasks) {
    const perEdge = task.per_edge_progress
    if (perEdge && Object.keys(perEdge).length > 0) {
      for (const [edgeId, snap] of Object.entries(perEdge)) {
        const prev = activeByEdge.get(edgeId)
        const p = Number(snap.progress ?? 0)
        activeByEdge.set(edgeId, {
          count: (prev?.count ?? 0) + 1,
          progress: Math.max(prev?.progress ?? 0, p),
          stage: String(snap.stage ?? prev?.stage ?? 'pending'),
        })
      }
    } else {
      const targetEdgeIds = task.target_edge_ids?.length
        ? task.target_edge_ids
        : task.edge_id
          ? [task.edge_id]
          : []
      for (const edgeId of targetEdgeIds) {
        const prev = activeByEdge.get(edgeId)
        activeByEdge.set(edgeId, {
          count: (prev?.count ?? 0) + 1,
          progress: task.overall_progress,
          stage: task.stage,
        })
      }
    }
  }

  const cx = CENTRAL_SLOT.x + CENTRAL_W / 2
  const cy = CENTRAL_SLOT.y + CENTRAL_H / 2

  return (
    <section className={styles.panel} aria-labelledby="theater-topology-title">
      <div className={styles.header}>
        <span>Runtime Topology</span>
        <h2 id="theater-topology-title">中心协同拓扑</h2>
        <p>边缘检测节点、中心研判服务与结构化证据链路的实时状态。</p>
      </div>

      <svg
        className={styles.svgCanvas}
        viewBox="0 0 1200 560"
        role="img"
        aria-label="edge-central collaboration topology"
      >
        {/* Edge → Central links */}
        {visibleEdges.map((edge, index) => {
          const slot = EDGE_SLOTS[index] ?? EDGE_SLOTS[0]
          const ex = slot.x + EDGE_W
          const ey = slot.y + EDGE_H / 2
          return (
            <g key={`link-${edge.edge_id}`}>
              <line x1={ex} y1={ey} x2={CENTRAL_SLOT.x} y2={cy} className={styles.link} />
              <circle cx={ex} cy={ey} r={4} className={styles.endpoint} />
              <circle cx={CENTRAL_SLOT.x} cy={cy} r={4} className={styles.endpoint} />
            </g>
          )
        })}

        {/* Central → Service links */}
        <line
          x1={CENTRAL_SLOT.x + CENTRAL_W}
          y1={cy}
          x2={SERVICE_SLOTS[0].x}
          y2={SERVICE_SLOTS[0].y + SERVICE_H / 2}
          className={styles.linkMuted}
        />
        <line
          x1={CENTRAL_SLOT.x + CENTRAL_W}
          y1={cy}
          x2={SERVICE_SLOTS[1].x}
          y2={SERVICE_SLOTS[1].y + SERVICE_H / 2}
          className={styles.linkMuted}
        />

        {/* Central pulse ring */}
        <circle cx={cx} cy={cy} r={30} className={styles.centralPulse} />

        {/* Central node */}
        <foreignObject x={CENTRAL_SLOT.x} y={CENTRAL_SLOT.y} width={CENTRAL_W} height={CENTRAL_H}>
          <div className={`${styles.card} ${styles.centralCard}`}>
            <span className={styles.cardTag}>中心控制面</span>
            <strong className={styles.cardTitle}>中心研判</strong>
            <small className={styles.cardDesc}>关联分析 / 复核决策 / 动作下发</small>
          </div>
        </foreignObject>

        {/* Service nodes */}
        {SERVICE_SLOTS.map((slot, i) => {
          const label = i === 0 ? '证据归档' : '研判问答'
          const title = i === 0 ? '案件与报告库' : '操作员查询'
          const desc = i === 0 ? '报告 / 案件 / 纠错记录' : '全网范围 / 单 edge 范围'
          return (
            <foreignObject key={`svc-${i}`} x={slot.x} y={slot.y} width={SERVICE_W} height={SERVICE_H}>
              <div className={`${styles.card} ${styles.serviceCard}`}>
                <span className={styles.cardTag}>{label}</span>
                <strong className={styles.cardTitle}>{title}</strong>
                <small className={styles.cardDesc}>{desc}</small>
              </div>
            </foreignObject>
          )
        })}

        {/* Edge nodes */}
        {visibleEdges.map((edge, index) => {
          const slot = EDGE_SLOTS[index] ?? EDGE_SLOTS[0]
          const active = activeByEdge.get(edge.edge_id)
          const isActive = !!active
          const progressLabel = isActive
            ? `${active.stage} ${active.progress}%`
            : edge.threat_count > 0
              ? `${edge.threat_count} 个威胁信号`
              : '待命'
          const statusLabel = isActive ? '检测中' : edge.status
          return (
            <foreignObject key={edge.edge_id} x={slot.x} y={slot.y} width={EDGE_W} height={EDGE_H}>
              <div className={`${styles.card} ${styles.edgeCard} ${isActive ? styles.activeEdge : riskTone(edge.risk_level)}`}>
                <div className={styles.nodeTopline}>
                  <span className={styles.cardTag}>{edge.display_name || edge.edge_id}</span>
                  <i className={styles.cardStatus}>{statusLabel}</i>
                </div>
                <strong className={styles.cardTitle}>{progressLabel}</strong>
                <small className={styles.cardDesc}>{isActive ? `${active.count} 个活跃任务` : `风险 ${edge.risk_level}`}</small>
              </div>
            </foreignObject>
          )
        })}
      </svg>
    </section>
  )
}
