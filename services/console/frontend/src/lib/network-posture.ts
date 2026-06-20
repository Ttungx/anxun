import type { EdgeLatestReport, EdgeSummary, Threat } from '../types/api'

/**
 * 一行全网态势：对应一个 edge 的最新检测结果摘要。
 *
 * 由 {@link buildNetworkPosture} 从 edge 清单 + 各 edge 最新报告聚合而来，
 * 纯展示用、不改后端。感染主机数由威胁明细按 `src_ip` 去重得到。
 */
export interface NetworkPostureRow {
  edgeId: string
  displayName: string
  status: string
  riskLevel: string
  /** 该 edge 检测到的威胁流数量（优先取报告明细数，回退到 edge summary）。 */
  threatCount: number
  /** 该 edge 聚合出的事件数量。 */
  incidentCount: number
  /** 首要威胁标签（取首个威胁分类，回退到首个事件标签）。 */
  primaryLabel: string
  /** 被判定异常的源 IP 去重集合（"感染主机"）。 */
  infectedHosts: string[]
  /** 该 edge 的完整最新报告（供明细展开渲染）。 */
  latestReport: EdgeLatestReport | null
}

/** 全网汇总指标。 */
export interface NetworkPostureSummary {
  edgeCount: number
  /** 有威胁或处于非 offline 状态且检出异常的 edge 数。 */
  alertedEdgeCount: number
  totalThreats: number
  totalIncidents: number
  /** 跨 edge 去重后的感染主机总数。 */
  totalInfectedHosts: number
}

const NO_LABEL = '待定'

function uniqueNonEmpty(values: string[]): string[] {
  return Array.from(new Set(values.filter((value) => value.trim() !== '')))
}

function derivePrimaryLabel(
  threats: Threat[],
  incidents: EdgeLatestReport['report']['incidents'],
): string {
  const threatLabel = threats[0]?.classification.primary_label
  if (threatLabel && threatLabel.trim() !== '') return threatLabel
  const incidentLabel = incidents?.[0]?.final_label
  if (incidentLabel && incidentLabel.trim() !== '') return incidentLabel
  return NO_LABEL
}

/**
 * 把 edge 清单与各 edge 最新报告聚合成全网态势行。
 *
 * 报告缺失（尚未检测、或拉取失败）的 edge 仍会产出一行，只是计数为 0、
 * `latestReport` 为 null —— 这样态势总览不会因为单个 edge 暂无数据而丢节点。
 */
export function buildNetworkPosture(
  edges: EdgeSummary[],
  reports: Record<string, EdgeLatestReport | null>,
): NetworkPostureRow[] {
  return edges.map((edge) => {
    const latestReport = reports[edge.edge_id] ?? null
    const report = latestReport?.report ?? null
    const threats = report?.threats ?? []
    const incidents = report?.incidents ?? []

    // 威胁数优先用报告明细（最准确）；报告缺明细时回退到 edge summary 的 threat_count。
    const threatCount =
      threats.length > 0 ? threats.length : (edge.threat_count ?? 0)

    const infectedHosts = uniqueNonEmpty(
      threats.map((threat) => threat.five_tuple?.src_ip ?? ''),
    )

    return {
      edgeId: edge.edge_id,
      displayName: edge.display_name || edge.edge_id,
      status: edge.status,
      riskLevel: (report?.incidents?.[0]?.risk_level || edge.risk_level || 'unknown'),
      threatCount,
      incidentCount: incidents.length,
      primaryLabel: derivePrimaryLabel(threats, incidents),
      infectedHosts,
      latestReport,
    }
  })
}

/**
 * 汇总全网态势行。感染主机跨 edge 去重。
 */
export function sumNetworkPosture(rows: NetworkPostureRow[]): NetworkPostureSummary {
  const allHosts: string[] = []
  let alertedEdgeCount = 0
  let totalThreats = 0
  let totalIncidents = 0

  for (const row of rows) {
    totalThreats += row.threatCount
    totalIncidents += row.incidentCount
    allHosts.push(...row.infectedHosts)
    const isAlerting = row.status !== 'offline' && (row.threatCount > 0 || row.incidentCount > 0)
    if (isAlerting) alertedEdgeCount += 1
  }

  return {
    edgeCount: rows.length,
    alertedEdgeCount,
    totalThreats,
    totalIncidents,
    totalInfectedHosts: uniqueNonEmpty(allHosts).length,
  }
}
