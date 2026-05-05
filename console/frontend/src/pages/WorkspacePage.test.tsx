import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { ScenarioSummary } from '../types/api'
import { WorkspacePage } from './WorkspacePage'

const scenarios: ScenarioSummary[] = [
  {
    scenario_id: 'false-positive',
    title: '高熵良性流量误报澄清',
    summary: 'central-agent 复核后驳回误报。',
    target_edges: ['edge1'],
    step_count: 1,
    tags: ['false_positive'],
    expected_review_decision: 'correct',
    expected_action_types: [],
    requires_context_request: false,
  },
]

function renderWorkspace() {
  render(
    <WorkspacePage
      sampleSource="demo"
      busy={false}
      sourceActions={{ onSelectUpload: vi.fn(), onSelectDemo: vi.fn() }}
      upload={{ onUpload: vi.fn() }}
      demo={{
        samples: [],
        selectedSampleId: null,
        isLoading: false,
        error: null,
        onSelect: vi.fn(),
        onStart: vi.fn(),
      }}
      broadcast={{
        enabled: false,
        selectedEdgeId: 'edge1',
        edgeIds: ['edge1'],
        onToggle: vi.fn(),
      }}
      scenarios={{
        items: scenarios,
        isLoading: false,
        error: null,
        latestRun: null,
        runBusyScenarioId: null,
        runError: null,
        onStartDryRun: vi.fn(),
      }}
      workspaceRuntime={{ activeTasks: [], activeTaskId: null, onSelectTask: vi.fn() }}
      workflowProgress={{ summaryCards: [], stageCards: [], nodeCards: [] }}
      resultSnapshot={{ result: null }}
    />,
  )
}

describe('WorkspacePage scenario integration', () => {
  it('renders scenario library alongside existing workspace sections', () => {
    renderWorkspace()

    expect(screen.getByText('任务创建区')).toBeInTheDocument()
    expect(screen.getByText('场景演示库')).toBeInTheDocument()
    expect(screen.getByText('高熵良性流量误报澄清')).toBeInTheDocument()
    expect(screen.getByText('最近场景 Dry-run')).toBeInTheDocument()
  })
})
