import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ActiveTaskRail } from './ActiveTaskRail'

describe('ActiveTaskRail', () => {
  it('highlights the active task and allows takeover switching', () => {
    const onSelectTask = vi.fn()

    render(
      <ActiveTaskRail
        tasks={[
          { task_id: 'task-1', filename: 'alpha.pcap', status: 'active', stage: 'flow_sketch', overall_progress: 18, recoverable: true },
          { task_id: 'task-2', filename: 'beta.pcap', status: 'stalled', stage: 'deep_analysis', overall_progress: 72, recoverable: true },
        ]}
        activeTaskId="task-2"
        onSelectTask={onSelectTask}
      />,
    )

    expect(screen.getByText('beta.pcap')).toBeInTheDocument()
    expect(screen.getByText('72%')).toBeInTheDocument()
    expect(screen.getByText('stalled')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /alpha\.pcap/i }))
    expect(onSelectTask).toHaveBeenCalledWith('task-1')
  })
})
