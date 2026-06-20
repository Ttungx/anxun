import type { ReactNode } from 'react'
import type { DetectionResult, Incident, Threat } from '../types/api'
import { buildIncidentCards, formatBytes } from '../lib/view-models'
import styles from './ResultArchive.module.css'

type DetectionDetailsProps = {
  /** 威胁明细；来自 DetectionResult.threats。 */
  threats: Threat[]
  /** 事件明细；来自 DetectionResult.incidents。 */
  incidents?: Incident[]
  /** 威胁总数（当明细不完整时用于显示"已检出但无明细"提示）。默认取 threats.length。 */
  threatCount?: number
  /** 是否渲染威胁证据区。设为 false 可只展示事件（如归档页的事件结论 disclosure）。 */
  showThreats?: boolean
  /** 是否渲染事件区。设为 false 可只展示威胁。默认 true。 */
  showIncidents?: boolean
  /** 无威胁时的提示文案。 */
  emptyHint?: { title: string; detail: string }
  /** 包裹内容（section 标题等）。不传则直接渲染列表。 */
  children?: ReactNode
}

/**
 * 威胁与事件明细的共享渲染。
 *
 * 从 ResultArchive 抽出，保证两处（归档页 disclosure、态势总览卡片）渲染一致。
 * 直接复用 ResultArchive.module.css 的 `.threatList/.threatCard/.tupleGrid` 类，
 * 视觉与归档页完全对齐。
 */
export function DetectionDetails({
  threats,
  incidents,
  threatCount,
  showThreats = true,
  showIncidents = true,
  emptyHint,
  children,
}: DetectionDetailsProps) {
  const incidentCards = showIncidents ? buildIncidentCards(incidents) : []
  const resolvedThreatCount = threatCount ?? threats.length
  const hasThreatDetails = threats.length > 0

  return (
    <div className={styles.threatSection}>
      {children}

      {incidentCards.length > 0 && (
        <div className={styles.threatList} aria-label="事件结论">
          {incidentCards.map((incident) => (
            <article key={incident.incidentId} className={styles.threatCard}>
              <div className={styles.threatHeader}>
                <div>
                  <strong>{incident.headline}</strong>
                  <span>{incident.finalLabel}</span>
                </div>
                <span>{incident.riskLevel}</span>
              </div>
              <div className={styles.tupleGrid}>
                <div>
                  <span>影响流数</span>
                  <strong>{incident.supportingThreatCount}</strong>
                </div>
                <div>
                  <span>关键证据</span>
                  <strong>{incident.topEvidenceSignals.join(', ') || '无'}</strong>
                </div>
                {incident.rationale && (
                  <div>
                    <span>判断理由</span>
                    <strong>{incident.rationale}</strong>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {showThreats && (
      <div className={styles.threatList} aria-label="威胁证据">
        {resolvedThreatCount === 0 ? (
          <div className={styles.emptyThreats}>
            <strong>{emptyHint?.title ?? '零威胁归档'}</strong>
            <p>{emptyHint?.detail ?? '本次样本未检测到异常候选，结果已按正常档案归档。'}</p>
          </div>
        ) : !hasThreatDetails ? (
          <div className={styles.emptyThreats}>
            <strong>威胁明细待补充</strong>
            <p>已检出异常，但当前结果未返回详细威胁记录。</p>
          </div>
        ) : (
          threats.map((threat) => (
            <article key={threat.id} className={styles.threatCard}>
              <div className={styles.threatHeader}>
                <div>
                  <strong>{threat.classification.primary_label}</strong>
                  <span>{threat.classification.secondary_label}</span>
                </div>
                <span>{(threat.classification.confidence * 100).toFixed(0)}%</span>
              </div>
              <div className={styles.tupleGrid}>
                <div>
                  <span>源 IP</span>
                  <strong>{threat.five_tuple.src_ip}</strong>
                </div>
                <div>
                  <span>源端口</span>
                  <strong>{threat.five_tuple.src_port}</strong>
                </div>
                <div>
                  <span>目标 IP</span>
                  <strong>{threat.five_tuple.dst_ip}</strong>
                </div>
                <div>
                  <span>目标端口</span>
                  <strong>{threat.five_tuple.dst_port}</strong>
                </div>
                <div>
                  <span>协议</span>
                  <strong>{threat.five_tuple.protocol}</strong>
                </div>
                <div>
                  <span>Token</span>
                  <strong>{threat.token_info.token_count}</strong>
                </div>
                <div>
                  <span>包数量</span>
                  <strong>{threat.flow_metadata.packet_count}</strong>
                </div>
                <div>
                  <span>流量字节</span>
                  <strong>{formatBytes(threat.flow_metadata.byte_count)}</strong>
                </div>
              </div>
            </article>
          ))
        )}
      </div>
      )}
    </div>
  )
}

/**
 * 便利包装：直接从 DetectionResult 取 threats/incidents 渲染明细。
 */
export function DetectionDetailsFromResult({
  result,
  emptyHint,
}: {
  result: DetectionResult
  emptyHint?: { title: string; detail: string }
}) {
  return (
    <DetectionDetails
      threats={result.threats}
      incidents={result.incidents}
      threatCount={result.statistics.anomaly_flows_detected}
      emptyHint={emptyHint}
    />
  )
}
