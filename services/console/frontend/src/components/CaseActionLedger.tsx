import { formatOptionalTimestamp, summarizePayload } from '../lib/case-collaboration'
import type { CaseActionRecord } from '../types/api'

type CaseActionLedgerProps = {
  actions: CaseActionRecord[]
}

export function CaseActionLedger({ actions }: CaseActionLedgerProps) {
  return (
    <section aria-label="case action ledger">
      <h4>动作账本</h4>
      {actions.length === 0 ? (
        <p>暂无动作记录</p>
      ) : (
        <ul>
          {actions.map((action) => (
            <li key={action.action_id}>
              <div>
                <strong>{action.action_type}</strong>
                <span>{action.status}</span>
                <span>{action.edge_id || 'unknown-edge'}</span>
                {action.runtime && <span>{`runtime: ${action.runtime}`}</span>}
              </div>
              <p>{summarizePayload(action.payload)}</p>
              <p>{`派发: ${formatOptionalTimestamp(action.dispatched_at)}`}</p>
              <p>{`确认: ${formatOptionalTimestamp(action.acknowledged_at)}`}</p>
              <p>{`生效: ${formatOptionalTimestamp(action.applied_at)}`}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
