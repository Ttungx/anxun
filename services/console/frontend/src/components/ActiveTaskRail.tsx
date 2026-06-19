import type { ActiveTaskSummary } from '../types/api'

type ActiveTaskRailProps = {
  tasks: ActiveTaskSummary[]
  activeTaskId: string | null
  onSelectTask: (taskId: string) => void
}

export function ActiveTaskRail({ tasks, activeTaskId, onSelectTask }: ActiveTaskRailProps) {
  return (
    <section aria-label="active-task-rail">
      {tasks.map((task) => (
        <button
          key={task.task_id}
          type="button"
          data-active={task.task_id === activeTaskId}
          aria-pressed={task.task_id === activeTaskId}
          onClick={() => onSelectTask(task.task_id)}
        >
          <strong>{task.filename || task.task_id}</strong>
          <span>{task.status}</span>
          <span>{task.stage}</span>
          <span>{task.overall_progress}%</span>
        </button>
      ))}
    </section>
  )
}
