import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { ScenarioSummary } from '../types/api'
import { ScenarioLibrary } from './ScenarioLibrary'

const scenarios: ScenarioSummary[] = [
  {
    scenario_id: 'apt-lateral',
    title: '跨边缘 APT 横向移动',
    summary: 'central-agent 关联多个 edge 并下发动作。',
    target_edges: ['edge1', 'edge2', 'edge3'],
    step_count: 3,
    tags: ['apt', 'cross_edge'],
    expected_review_decision: 'confirm',
    expected_action_types: ['track_entity'],
    requires_context_request: false,
  },
]

describe('ScenarioLibrary', () => {
  it('renders scenario cards and starts a dry-run', () => {
    const onStartDryRun = vi.fn()

    render(
      <ScenarioLibrary
        scenarios={scenarios}
        isLoading={false}
        error={null}
        busyScenarioId={null}
        onStartDryRun={onStartDryRun}
      />,
    )

    expect(screen.getByText('场景演示库')).toBeInTheDocument()
    expect(screen.getByText('跨边缘 APT 横向移动')).toBeInTheDocument()
    expect(screen.getByText('edge1, edge2, edge3')).toBeInTheDocument()
    expect(screen.getByText('步骤 3')).toBeInTheDocument()
    expect(screen.getByText('review: confirm')).toBeInTheDocument()
    expect(screen.getByText('actions: track_entity')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Dry-run 跨边缘 APT 横向移动' }))

    expect(onStartDryRun).toHaveBeenCalledWith('apt-lateral')
  })

  it('renders loading, error, and empty states', () => {
    const { rerender } = render(
      <ScenarioLibrary
        scenarios={[]}
        isLoading
        error={null}
        busyScenarioId={null}
        onStartDryRun={vi.fn()}
      />,
    )
    expect(screen.getByText('场景加载中...')).toBeInTheDocument()

    rerender(
      <ScenarioLibrary
        scenarios={[]}
        isLoading={false}
        error="场景加载失败"
        busyScenarioId={null}
        onStartDryRun={vi.fn()}
      />,
    )
    expect(screen.getByText('场景加载失败')).toBeInTheDocument()

    rerender(
      <ScenarioLibrary
        scenarios={[]}
        isLoading={false}
        error={null}
        busyScenarioId={null}
        onStartDryRun={vi.fn()}
      />,
    )
    expect(screen.getByText('暂无可用演示场景')).toBeInTheDocument()
  })
})
