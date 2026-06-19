type ProgressBoardProps = {
  overallProgress: number
  stageProgress: number
  stageLabel: string
  stageDetail?: string
  stageCounters: Record<string, number>
  status: string
  message: string
  lastProgressAt?: string | null
}

function formatCounterText(stageCounters: Record<string, number>): string | null {
  const completed = stageCounters.completed ?? stageCounters.processed ?? stageCounters.windows_completed
  const total = stageCounters.total ?? stageCounters.total_windows
  if (typeof completed === 'number' && typeof total === 'number' && total > 0) {
    return `${completed} / ${total}`
  }

  if ('queued' in stageCounters || 'inflight' in stageCounters || 'completed' in stageCounters) {
    return `${stageCounters.queued ?? 0} queued / ${stageCounters.inflight ?? 0} inflight / ${stageCounters.completed ?? 0} completed`
  }

  return Object.entries(stageCounters)
    .slice(0, 3)
    .map(([key, value]) => `${key}: ${value}`)
    .join(' / ')
}

function formatQueueHealth(stageCounters: Record<string, number>): string | null {
  if ('queued' in stageCounters || 'inflight' in stageCounters || 'completed' in stageCounters) {
    return `${stageCounters.queued ?? 0} queued / ${stageCounters.inflight ?? 0} inflight / ${stageCounters.completed ?? 0} completed`
  }

  return null
}

export function ProgressBoard(props: ProgressBoardProps) {
  const counterText = formatCounterText(props.stageCounters)
  const queueHealth = formatQueueHealth(props.stageCounters)
  const message = props.message.trim()
  const stageDetail = props.stageDetail?.trim() ?? ''
  const showStageDetail = stageDetail.length > 0 && stageDetail !== message

  return (
    <section aria-label="progress-board">
      <div>
        <span>总体进度</span>
        <strong>{props.overallProgress}%</strong>
      </div>
      <div>
        <span>{props.stageLabel}</span>
        <strong>{props.stageProgress}%</strong>
      </div>
      {counterText ? <p>{counterText}</p> : null}
      {queueHealth ? <p>{queueHealth}</p> : null}
      {props.status === 'failed' ? <p>任务失败</p> : null}
      {message ? <p>{message}</p> : null}
      {showStageDetail ? <p>{stageDetail}</p> : null}
      {props.lastProgressAt ? <p>{props.lastProgressAt}</p> : null}
    </section>
  )
}
