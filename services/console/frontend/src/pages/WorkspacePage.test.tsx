import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { WorkspacePage } from './WorkspacePage'

const demoSamples = [
  {
    id: 'dns-tunnel',
    filename: 'dns-tunnel.pcapng',
    display_name: 'DNS 隧道外联',
    size_bytes: 512_000,
  },
  {
    id: 'http-beacon',
    filename: 'http-beacon.pcap',
    display_name: 'HTTP Beacon 回连',
    size_bytes: 256_000,
  },
]

function renderWorkspace(overrides: Partial<Parameters<typeof WorkspacePage>[0]> = {}) {
  const defaultProps: Parameters<typeof WorkspacePage>[0] = {
    sampleSource: 'demo',
    busy: false,
    sourceActions: { onSelectUpload: vi.fn(), onSelectDemo: vi.fn() },
    upload: { onUpload: vi.fn() },
    demo: {
      samples: demoSamples,
      selectedSampleId: 'dns-tunnel',
      isLoading: false,
      error: null,
      onSelect: vi.fn(),
      onStart: vi.fn(),
    },
    broadcast: {
      enabled: false,
      selectedEdgeId: 'edge-1',
      edgeIds: ['edge-1', 'edge-2', 'edge-3'],
      onToggle: vi.fn(),
    },
    edgeAssignment: {
      rows: [
        {
          edgeId: 'edge-1',
          displayName: 'edge-1',
          selectedSampleId: 'dns-tunnel',
          status: 'Ready',
        },
        {
          edgeId: 'edge-2',
          displayName: 'edge-2',
          selectedSampleId: null,
          status: 'Select sample',
        },
        {
          edgeId: 'edge-3',
          displayName: 'edge-3',
          selectedSampleId: 'http-beacon',
          status: 'Ready',
        },
      ],
      samples: demoSamples,
      busyEdgeIds: [],
      onAssignSample: vi.fn(),
      onAssignAll: vi.fn(),
      onStartAll: vi.fn(),
    },
    workspaceRuntime: { activeTasks: [], activeTaskId: null, onSelectTask: vi.fn() },
    workflowProgress: { summaryCards: [], stageCards: [], nodeCards: [] },
    resultSnapshot: { result: null },
    networkPosture: { rows: [], loading: false, error: null },
  }

  render(
    <WorkspacePage
      {...defaultProps}
      {...overrides}
      demo={{ ...defaultProps.demo, ...overrides.demo }}
      broadcast={{ ...defaultProps.broadcast, ...overrides.broadcast }}
      edgeAssignment={{ ...defaultProps.edgeAssignment, ...overrides.edgeAssignment }}
      workspaceRuntime={{ ...defaultProps.workspaceRuntime, ...overrides.workspaceRuntime }}
      workflowProgress={{ ...defaultProps.workflowProgress, ...overrides.workflowProgress }}
      resultSnapshot={{ ...defaultProps.resultSnapshot, ...overrides.resultSnapshot }}
      networkPosture={{ ...defaultProps.networkPosture, ...overrides.networkPosture }}
    />,
  )

  return defaultProps
}

describe('WorkspacePage edge sample assignment', () => {
  it('renders per-edge sample assignment rows without scenario panels', () => {
    renderWorkspace()

    expect(screen.getByText('任务创建区')).toBeInTheDocument()
    expect(screen.getByText('Multi-Edge Assignment')).toBeInTheDocument()
    expect(screen.getByTestId('edge-assignment-row-edge-1')).toBeInTheDocument()
    expect(screen.getByTestId('edge-assignment-row-edge-2')).toBeInTheDocument()
    expect(screen.getByTestId('edge-assignment-row-edge-3')).toBeInTheDocument()
    expect(screen.getAllByText('Ready')).toHaveLength(2)
    expect(screen.getByText('Select sample')).toBeInTheDocument()
    expect(screen.queryByText('场景演示库')).not.toBeInTheDocument()
    expect(screen.queryByText('最近场景 Dry-run')).not.toBeInTheDocument()
  })

  it('assigns samples per edge, applies one sample to all edges, and starts assigned edges', () => {
    const onAssignSample = vi.fn()
    const onAssignAll = vi.fn()
    const onStartAll = vi.fn()

    renderWorkspace({
      edgeAssignment: {
        rows: [
          {
            edgeId: 'edge-1',
            displayName: 'edge-1',
            selectedSampleId: 'dns-tunnel',
            status: 'Ready',
          },
          {
            edgeId: 'edge-2',
            displayName: 'edge-2',
            selectedSampleId: null,
            status: 'Select sample',
          },
        ],
        samples: demoSamples,
        busyEdgeIds: [],
        onAssignSample,
        onAssignAll,
        onStartAll,
      },
    })

    const edge2Row = screen.getByTestId('edge-assignment-row-edge-2')
    fireEvent.change(within(edge2Row).getByLabelText('edge-2 样本'), {
      target: { value: 'http-beacon' },
    })
    expect(onAssignSample).toHaveBeenCalledWith('edge-2', 'http-beacon')

    fireEvent.click(screen.getByRole('button', { name: '将当前样本分配给全部 edge' }))
    expect(onAssignAll).toHaveBeenCalledWith('dns-tunnel')

    fireEvent.click(screen.getByRole('button', { name: '开始检测' }))
    expect(onStartAll).toHaveBeenCalledTimes(1)
  })
})
