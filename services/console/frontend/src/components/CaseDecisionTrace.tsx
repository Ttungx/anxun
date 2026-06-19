import { summarizePayload } from '../lib/case-collaboration'
import type { CaseReviewDecision } from '../types/api'

type CaseDecisionTraceProps = {
  runtime?: string | null
  review: CaseReviewDecision
  decisionTrace?: Array<Record<string, unknown>>
}

function formatConfidence(value?: number | null): string {
  return typeof value === 'number' ? String(value) : '未记录'
}

export function CaseDecisionTrace({ runtime, review, decisionTrace = [] }: CaseDecisionTraceProps) {
  return (
    <section aria-label="case decision trace">
      <h4>决策轨迹</h4>
      <p>{`runtime: ${runtime || '未记录'}`}</p>
      <p>{`decision: ${review.decision || '未执行'}`}</p>
      <p>{`final_label: ${review.final_label || '待复核'}`}</p>
      <p>{`confidence: ${formatConfidence(review.final_confidence)}`}</p>
      <p>{`reason: ${review.reason || '未记录'}`}</p>
      {decisionTrace.length === 0 ? (
        <p>暂无详细决策轨迹</p>
      ) : (
        <ol>
          {decisionTrace.slice(0, 6).map((entry, index) => (
            <li key={index}>{summarizePayload(entry)}</li>
          ))}
        </ol>
      )}
    </section>
  )
}
