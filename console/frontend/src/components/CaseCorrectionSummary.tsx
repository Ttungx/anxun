import type { CorrectionRecord } from '../types/api'

type CaseCorrectionSummaryProps = {
  corrections: CorrectionRecord[]
}

export function CaseCorrectionSummary({ corrections }: CaseCorrectionSummaryProps) {
  return (
    <section aria-label="case correction summary">
      <h4>纠错沉淀</h4>
      {corrections.length === 0 ? (
        <p>暂无纠错记录</p>
      ) : (
        <ul>
          {corrections.map((correction) => (
            <li key={correction.record_id}>
              <strong>{`${correction.edge_label} → ${correction.central_label}`}</strong>
              <p>{correction.edge_id}</p>
              <p>{correction.correction_reason}</p>
              {correction.review_notes && <p>{correction.review_notes}</p>}
              <p>{correction.review_status}</p>
              <p>{correction.created_at}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
