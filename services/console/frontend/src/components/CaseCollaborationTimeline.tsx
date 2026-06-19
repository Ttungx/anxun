import { formatOptionalTimestamp, sortTimelineEntries, summarizePayload } from '../lib/case-collaboration'
import type { CaseTimelineEntry } from '../types/api'

type CaseCollaborationTimelineProps = {
  entries: CaseTimelineEntry[]
}

export function CaseCollaborationTimeline({ entries }: CaseCollaborationTimelineProps) {
  const orderedEntries = sortTimelineEntries(entries)

  return (
    <section aria-label="case collaboration timeline">
      <h4>协同时间线</h4>
      {orderedEntries.length === 0 ? (
        <p>暂无协同时间线事件</p>
      ) : (
        <ol>
          {orderedEntries.map((entry, index) => (
            <li key={entry.entry_id ?? `${entry.entry_type}-${entry.created_at}-${index}`}>
              <div>
                <strong>{entry.entry_type}</strong>
                <span>{entry.agent_role || 'unknown-agent'}</span>
                {entry.runtime && <span>{`runtime: ${entry.runtime}`}</span>}
              </div>
              <p>{formatOptionalTimestamp(entry.created_at)}</p>
              <p>{summarizePayload(entry.payload)}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
