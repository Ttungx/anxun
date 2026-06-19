type StageDetail = {
  id: string
  label: string
  detail: string
  state: 'done' | 'active' | 'queued' | 'stalled' | 'failed'
}

type StageDetailBoardProps = {
  stages: StageDetail[]
  activeStage: string
}

export function StageDetailBoard({ stages, activeStage }: StageDetailBoardProps) {
  return (
    <section aria-label="stage-detail-board">
      {stages.map((stage) => (
        <article
          key={stage.id}
          data-state={stage.state}
          data-active={stage.id === activeStage}
        >
          <strong>{stage.label}</strong>
          <p>{stage.detail}</p>
        </article>
      ))}
    </section>
  )
}
