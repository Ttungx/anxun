import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App, { getValidSelectedEdgeId } from './App'
import * as client from './api/client'

vi.mock('./api/client', () => ({
  uploadPcap: vi.fn(),
  getActiveTasks: vi.fn(),
  getTaskStatus: vi.fn(),
  getTaskResult: vi.fn(),
  getDemoSamples: vi.fn(),
  startDemoDetection: vi.fn(),
  getEdges: vi.fn(),
  getEdgeReports: vi.fn(),
  getLatestEdgeReport: vi.fn(),
  startEdgeAnalysis: vi.fn(),
  startNetworkAnalysis: vi.fn(),
  getCases: vi.fn(),
  getCase: vi.fn(),
  triggerCaseReview: vi.fn(),
  getCorrections: vi.fn(),
  getObservabilitySummary: vi.fn(),
  requestHumanReview: vi.fn(),
  submitHumanReview: vi.fn(),
  sendChatMessage: vi.fn(),
}))

function createDeferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })

  return { promise, resolve, reject }
}

function buildCorrelationSummary(caseId: string, edgeIds: string[] = [], signalValues: string[] = []) {
  return {
    case_id: caseId,
    event_count: Math.max(1, signalValues.length || 1),
    edge_count: edgeIds.length,
    edge_ids: edgeIds,
    label_counts: {},
    cross_edge_signal_count: signalValues.length,
    cross_edge_signals: signalValues.map((signalValue, index) => ({
      signal_type: 'shared_ioc',
      signal_key: `signal-${index + 1}`,
      signal_value: signalValue,
      edge_ids: edgeIds,
      event_ids: [`event-${index + 1}`],
      source_paths: ['event.lightweight_evidence.iocs[]'],
    })),
    time_window: {
      first_reported_at: null,
      last_reported_at: null,
      window_seconds: 0,
    },
  }
}

afterEach(() => {
  vi.clearAllMocks()
  vi.useRealTimers()
})

beforeEach(() => {
  window.localStorage.clear()
  const latestEdgeReport = {
    edge_id: 'edge1',
    report_id: 'edge1-report-001',
    generated_at: '2026-04-07T08:00:00Z',
    summary: {
      headline: '2 threats detected on edge1',
      risk_level: 'high',
      threat_count: 2,
      bandwidth_saved_percent: 87.5,
    },
    report: {
      meta: {
        task_id: 'edge1-task-001',
        timestamp: '2026-04-07T08:00:00Z',
        agent_version: 'edge-agent-v1',
        processing_time_ms: 4200,
        central_reporting: {
          status: 'uploaded',
          central_url: 'http://central-agent:8003',
          central_report_id: 'edge1-report-001',
        },
      },
      statistics: {
        total_packets: 4096,
        total_flows: 128,
        normal_flows_dropped: 120,
        anomaly_flows_detected: 8,
        svm_filter_rate: '93.8%',
        bandwidth_reduction: '12.4x',
      },
      threats: [
        {
          id: 'threat-1',
          five_tuple: {
            src_ip: '10.0.0.1',
            src_port: 443,
            dst_ip: '10.0.0.8',
            dst_port: 58000,
            protocol: 'TCP',
          },
          classification: {
            primary_label: 'C2',
            secondary_label: 'Beaconing',
            confidence: 0.92,
            model: 'llm-analyst',
          },
          flow_metadata: {
            start_time: '2026-04-07T08:00:00Z',
            end_time: '2026-04-07T08:00:02Z',
            packet_count: 12,
            byte_count: 2048,
            avg_packet_size: 170.6,
          },
          token_info: {
            token_count: 88,
            truncated: false,
          },
        },
      ],
      metrics: {
        original_pcap_size_bytes: 4_194_304,
        json_output_size_bytes: 524_288,
        bandwidth_saved_percent: 87.5,
      },
    },
  }
  const previousEdgeReport = {
    edge_id: 'edge1',
    report_id: 'edge1-report-000',
    generated_at: '2026-04-07T06:30:00Z',
    summary: {
      headline: '1 threat detected on edge1',
      risk_level: 'medium',
      threat_count: 1,
      bandwidth_saved_percent: 82.1,
    },
    report: {
      meta: {
        task_id: 'edge1-task-000',
        timestamp: '2026-04-07T06:30:00Z',
        agent_version: 'edge-agent-v1',
        processing_time_ms: 3600,
        central_reporting: {
          status: 'failed',
          error: 'central-agent timeout',
        },
      },
      statistics: {
        total_packets: 2048,
        total_flows: 64,
        normal_flows_dropped: 63,
        anomaly_flows_detected: 1,
        svm_filter_rate: '98.4%',
        bandwidth_reduction: '82.1%',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 2_097_152,
        json_output_size_bytes: 375_390,
        bandwidth_saved_percent: 82.1,
      },
    },
  }

  vi.mocked(client.getEdges).mockResolvedValue([
    {
      edge_id: 'edge1',
      display_name: 'Edge 1',
      status: 'online',
      location: 'Singapore Rack A',
      last_reported_at: '2026-04-07T08:00:00Z',
      threat_count: 2,
      risk_level: 'high',
    },
    {
      edge_id: 'edge2',
      display_name: 'Edge 2',
      status: 'online',
      location: 'Singapore Rack B',
      last_reported_at: '2026-04-07T08:02:00Z',
      threat_count: 0,
      risk_level: 'low',
    },
  ])
  vi.mocked(client.getLatestEdgeReport).mockResolvedValue(latestEdgeReport)
  vi.mocked(client.getEdgeReports).mockResolvedValue([latestEdgeReport, previousEdgeReport])
  vi.mocked(client.getActiveTasks).mockResolvedValue([])
  vi.mocked(client.startEdgeAnalysis).mockImplementation(async (edgeId) => ({
    edge_id: edgeId,
    report_id: `${edgeId}-report-refresh`,
    generated_at: '2026-04-07T09:00:00Z',
    summary: {
      headline: `manual analysis finished for ${edgeId}`,
      risk_level: 'medium',
      threat_count: 1,
      bandwidth_saved_percent: 81.3,
    },
    report: {
      meta: {
        task_id: `${edgeId}-task-refresh`,
        timestamp: '2026-04-07T09:00:00Z',
        agent_version: 'edge-agent-v1',
        processing_time_ms: 3100,
      },
      statistics: {
        total_packets: 2048,
        total_flows: 64,
        normal_flows_dropped: 63,
        anomaly_flows_detected: 1,
        svm_filter_rate: '98.4%',
        bandwidth_reduction: '81.3%',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 2_097_152,
        json_output_size_bytes: 392_014,
        bandwidth_saved_percent: 81.3,
      },
    },
  }))
  vi.mocked(client.startNetworkAnalysis).mockResolvedValue({
    analysis_id: 'network-analysis-001',
    generated_at: '2026-04-07T09:30:00Z',
    summary: {
      edge_count: 2,
      edges_with_alerts: 1,
      total_threats: 3,
      highest_risk_edge: 'edge1',
      recommended_action: 'Escalate edge1 for human review',
    },
    edges: [
      {
        edge_id: 'edge1',
        display_name: 'Edge 1',
        threat_count: 3,
        risk_level: 'high',
        generated_at: '2026-04-07T09:28:00Z',
      },
      {
        edge_id: 'edge2',
        display_name: 'Edge 2',
        threat_count: 0,
        risk_level: 'low',
        generated_at: '2026-04-07T09:27:00Z',
      },
    ],
  })
  vi.mocked(client.getCases).mockResolvedValue([])
  vi.mocked(client.getCase).mockRejectedValue(new Error('case not found'))
  vi.mocked(client.triggerCaseReview).mockResolvedValue({
    case_id: 'case-001',
    decision: 'request_more_context',
    final_label: null,
    final_confidence: null,
    reason: 'Need correlated context',
    context: {},
  })
  vi.mocked(client.getCorrections).mockResolvedValue([])
  vi.mocked(client.getObservabilitySummary).mockResolvedValue({
    generated_at: '2026-05-01T08:00:00Z',
    case_count_by_status: {
      resolved: 2,
      needs_human_review: 1,
    },
    timeline_event_count_by_agent_role: {
      edge: 4,
      review: 3,
      action: 2,
    },
    timeline_event_count_by_type: {
      event_ingested: 4,
      case_reviewed: 3,
    },
    timeline_event_count_by_role_and_type: {
      review: {
        case_reviewed: 3,
      },
    },
    action_count_by_status: {
      sent: 1,
      applied: 1,
    },
    action_failure_rate: 0.125,
    review_decision_latency_ms_avg: 1200,
  })
  vi.mocked(client.sendChatMessage).mockResolvedValue({
    message_id: 'chat-001',
    reply: 'ready',
    analysis: null,
    timestamp: '2026-05-12T10:00:00Z',
  })
})

describe('App', () => {
  it('auto-recovers the most recent unfinished task on refresh', async () => {
    window.localStorage.setItem(
      'console.taskSession',
      JSON.stringify({
        taskId: 'task-recover',
        lastSeenStatus: 'active',
        selectedAt: '2026-04-20T15:00:00Z',
        isUserPinned: false,
      }),
    )
    vi.mocked(client.getActiveTasks).mockResolvedValue([
      {
        task_id: 'task-recover',
        status: 'active',
        stage: 'flow_sketch',
        overall_progress: 18,
        stage_progress: 40,
        filename: 'recover.pcap',
        recoverable: true,
      },
    ])
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-recover',
      status: 'active',
      stage: 'flow_sketch',
      progress: 18,
      overall_progress: 18,
      stage_progress: 40,
      stage_counters: { packets_ingested: 640, total_packets: 4096 },
      message: '正在构建流草图',
    })

    render(<App />)

    expect((await screen.findAllByText(/recover\.pcap/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText('18%')).length).toBeGreaterThan(0)
    expect(within(screen.getByLabelText('active-task-rail')).getByText('recover.pcap')).toBeInTheDocument()
  })

  it('shows waiting-heartbeat recovery state for recovered active tasks without a fresh heartbeat', async () => {
    window.localStorage.setItem(
      'console.taskSession',
      JSON.stringify({
        taskId: 'task-recover-heartbeat',
        lastSeenStatus: 'active',
        selectedAt: '2026-04-21T10:00:00Z',
        isUserPinned: false,
      }),
    )
    window.localStorage.setItem(
      'workspace-progress.task-topology',
      JSON.stringify({
        'task-recover-heartbeat': {
          targetEdgeIds: ['edge1'],
          liveEdgeId: 'edge1',
        },
      }),
    )
    vi.mocked(client.getActiveTasks).mockResolvedValue([
      {
        task_id: 'task-recover-heartbeat',
        status: 'active',
        stage: 'deep_analysis',
        overall_progress: 76,
        stage_progress: 45,
        filename: 'recover-heartbeat.pcap',
        last_progress_at: null,
        recoverable: true,
      },
    ])
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-recover-heartbeat',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 124, total_windows: 270, queued: 146, inflight: 0 },
      message: '正在恢复进行中的任务状态',
      last_progress_at: null,
    })

    render(<App />)

    expect((await screen.findAllByText(/recover-heartbeat\.pcap/)).length).toBeGreaterThan(0)
    const stageColumn = screen.getByLabelText('stage-progress-column')
    const stalledStageCard = stageColumn.querySelector('article[data-status="stalled"]')
    expect(stalledStageCard).not.toBeNull()
    expect(stalledStageCard).toHaveTextContent('等待心跳恢复')
    expect(stalledStageCard).toHaveTextContent('仍未收到新的运行心跳')

    const nodeLane = screen.getByLabelText('node-progress-lane')
    const liveEdgeCard = within(nodeLane).getByText('edge1').closest('article')
    expect(liveEdgeCard).not.toBeNull()
    expect(liveEdgeCard).toHaveTextContent('等待同步')
    expect(liveEdgeCard?.querySelector('[aria-hidden="true"]')).toBeNull()
  })

  it('falls back to current edge inventory when a recovered task has no persisted topology', async () => {
    window.localStorage.setItem(
      'console.taskSession',
      JSON.stringify({
        taskId: 'task-recover-fallback',
        lastSeenStatus: 'active',
        selectedAt: '2026-04-21T10:00:00Z',
        isUserPinned: false,
      }),
    )
    vi.mocked(client.getActiveTasks).mockResolvedValue([
      {
        task_id: 'task-recover-fallback',
        status: 'active',
        stage: 'flow_sketch',
        overall_progress: 18,
        stage_progress: 40,
        filename: 'recover-fallback.pcap',
        recoverable: true,
      },
    ])
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-recover-fallback',
      status: 'active',
      stage: 'flow_sketch',
      progress: 18,
      overall_progress: 18,
      stage_progress: 40,
      stage_counters: { packets_ingested: 640, total_packets: 4096 },
      message: '正在构建流草图',
      last_progress_at: new Date().toISOString(),
    })

    render(<App />)

    expect((await screen.findAllByText(/recover-fallback\.pcap/)).length).toBeGreaterThan(0)
    const nodeLane = screen.getByLabelText('node-progress-lane')
    expect(within(nodeLane).getByText('edge1')).toBeInTheDocument()
    expect(within(nodeLane).queryByText('0 total')).not.toBeInTheDocument()
  })

  it('clears previous task counters before taking over another active task', async () => {
    window.localStorage.setItem(
      'console.taskSession',
      JSON.stringify({
        taskId: 'task-alpha',
        lastSeenStatus: 'active',
        selectedAt: '2026-04-21T10:00:00Z',
        isUserPinned: false,
      }),
    )
    vi.mocked(client.getActiveTasks).mockResolvedValue([
      {
        task_id: 'task-alpha',
        status: 'active',
        stage: 'flow_sketch',
        overall_progress: 18,
        stage_progress: 40,
        filename: 'alpha.pcap',
        recoverable: true,
      },
      {
        task_id: 'task-beta',
        status: 'active',
        stage: 'deep_analysis',
        overall_progress: 76,
        stage_progress: 45,
        filename: 'beta.pcap',
        recoverable: true,
      },
    ])

    const takeoverDeferred = createDeferred<Awaited<ReturnType<typeof client.getTaskStatus>>>()
    vi.mocked(client.getTaskStatus).mockImplementation((taskId: string) => {
      if (taskId === 'task-alpha') {
        return Promise.resolve({
          task_id: 'task-alpha',
          status: 'active',
          stage: 'flow_sketch',
          progress: 18,
          overall_progress: 18,
          stage_progress: 40,
          stage_counters: { packets_ingested: 640, total_packets: 4096 },
          message: '正在构建流草图',
          last_progress_at: '2026-04-21T10:00:20Z',
        })
      }

      if (taskId === 'task-beta') {
        return takeoverDeferred.promise
      }

      throw new Error(`unexpected task ${taskId}`)
    })

    render(<App />)

    expect(await screen.findByText('640 / 4096')).toBeInTheDocument()
    fireEvent.click(within(screen.getByLabelText('active-task-rail')).getByRole('button', { name: /beta\.pcap/i }))
    expect(screen.queryByText('640 / 4096')).not.toBeInTheDocument()

    takeoverDeferred.resolve({
      task_id: 'task-beta',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 21, total: 50, queued: 29, inflight: 2 },
      message: '深度分析处理中',
      last_progress_at: '2026-04-21T10:00:25Z',
    })

    expect(await screen.findByText('21 / 50')).toBeInTheDocument()
  })

  it('degrades to reconnecting instead of failing after repeated sync errors', async () => {
    vi.mocked(client.getActiveTasks).mockResolvedValue([
      {
        task_id: 'task-reconnect',
        status: 'active',
        stage: 'flow_sketch',
        overall_progress: 18,
        stage_progress: 40,
        filename: 'reconnect.pcap',
        recoverable: true,
      },
    ])
    vi.mocked(client.getTaskStatus).mockRejectedValue(new Error('sync down'))
    vi.useFakeTimers()

    render(<App />)

    await vi.advanceTimersByTimeAsync(3100)

    expect(screen.getByText(/状态同步中断，正在重连/)).toBeInTheDocument()
    expect(screen.queryByText(/sync down/)).not.toBeInTheDocument()

    vi.useRealTimers()
  })

  it('falls back to the first valid edge when the current selection is no longer routable', () => {
    expect(
      getValidSelectedEdgeId('edge2', [
        {
          edge_id: 'edge1',
          display_name: 'Edge 1',
          status: 'online',
          location: 'Singapore Rack A',
          last_reported_at: '2026-04-07T08:00:00Z',
          threat_count: 2,
          risk_level: 'high',
        },
      ]),
    ).toBe('edge1')
  })

  it('opens on 协同态势 by default and hides workspace-only controls', async () => {
    render(<App />)

    expect(await screen.findByRole('heading', { name: '协同态势' })).toBeInTheDocument()
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '本地上传' })).not.toBeInTheDocument()
  })

  it('renders distinct page bodies for workspace and archive', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    expect(await screen.findByTestId('page-header')).toHaveTextContent('检测工作台')
    expect(screen.getByText('Sample Source')).toBeInTheDocument()
    expect(screen.queryByText('案件复核')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))
    expect(await screen.findByTestId('page-header')).toHaveTextContent('威胁归档')
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
    expect(screen.getByText('案件复核')).toBeInTheDocument()
  })

  it('uses a non-sticky page header for the active page', async () => {
    const { container } = render(<App />)

    await screen.findByRole('heading', { name: '协同态势' })

    const header = container.querySelector('[data-testid="page-header"]')
    expect(header).toBeInTheDocument()
    expect(header).not.toHaveClass('topbar')
    expect(header).not.toHaveAttribute('data-sticky', 'true')
  })

  it('renders overview as a summary page with edge inventory, recent activity, and no upload form', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))

    expect(await screen.findByText('边缘节点列表')).toBeInTheDocument()
    expect(screen.getByText('全网综合研判')).toBeInTheDocument()
    expect(screen.getByText('最近活动')).toBeInTheDocument()
    expect(screen.queryByText('本地上传')).not.toBeInTheDocument()
    expect(screen.queryByText('演示样本')).not.toBeInTheDocument()
  })

  it('renders the workspace page as task creation plus stage tracking', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    expect(await screen.findByText('Sample Source')).toBeInTheDocument()
    expect(screen.getByText('本地上传')).toBeInTheDocument()
    expect(screen.getByText('演示样本')).toBeInTheDocument()
    expect(screen.getByText('结果快照')).toBeInTheDocument()
    expect(screen.queryByText('案件复核')).not.toBeInTheDocument()
  })

  it('starts demo detection once for each assigned workspace edge sample', async () => {
    vi.mocked(client.getEdges).mockResolvedValue([
      {
        edge_id: 'edge-1',
        display_name: 'edge-1',
        status: 'online',
        location: 'Singapore Rack A',
        last_reported_at: '2026-05-12T08:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
      {
        edge_id: 'edge-2',
        display_name: 'edge-2',
        status: 'online',
        location: 'Singapore Rack B',
        last_reported_at: '2026-05-12T08:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
      {
        edge_id: 'edge-3',
        display_name: 'edge-3',
        status: 'online',
        location: 'Singapore Rack C',
        last_reported_at: '2026-05-12T08:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
    ])
    vi.mocked(client.getDemoSamples).mockResolvedValue([
      {
        id: 'dns-tunnel',
        filename: 'dns-tunnel.pcapng',
        display_name: 'DNS 隧道外联',
        size_bytes: 524_288,
      },
      {
        id: 'http-beacon',
        filename: 'http-beacon.pcap',
        display_name: 'HTTP Beacon 回连',
        size_bytes: 262_144,
      },
    ])
    vi.mocked(client.startDemoDetection)
      .mockResolvedValueOnce({
        status: 'accepted',
        task_id: 'edge-1-task',
        message: 'edge-1 accepted',
      })
      .mockResolvedValueOnce({
        status: 'accepted',
        task_id: 'edge-2-task',
        message: 'edge-2 accepted',
      })
      .mockResolvedValueOnce({
        status: 'accepted',
        task_id: 'edge-3-task',
        message: 'edge-3 accepted',
      })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(1)
    })

    fireEvent.click(screen.getByRole('button', { name: '选择 DNS 隧道外联 演示样本' }))
    fireEvent.click(screen.getByRole('button', { name: '将当前样本分配给全部 edge' }))
    fireEvent.change(screen.getByLabelText('edge-2 样本'), {
      target: { value: 'http-beacon' },
    })
    fireEvent.click(screen.getByRole('button', { name: '开始检测' }))

    await waitFor(() => {
      expect(client.startDemoDetection).toHaveBeenCalledTimes(3)
    })
    expect(client.startDemoDetection).toHaveBeenNthCalledWith(
      1,
      'dns-tunnel',
      'edge-1',
      false,
      [],
      expect.any(AbortSignal),
    )
    expect(client.startDemoDetection).toHaveBeenNthCalledWith(
      2,
      'http-beacon',
      'edge-2',
      false,
      [],
      expect.any(AbortSignal),
    )
    expect(client.startDemoDetection).toHaveBeenNthCalledWith(
      3,
      'dns-tunnel',
      'edge-3',
      false,
      [],
      expect.any(AbortSignal),
    )
  })

  it('renders archive as list-plus-detail instead of a shared long control-plane page', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByRole('region', { name: '归档列表' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: '归档详情' })).toBeInTheDocument()
    expect(screen.queryByText('Sample Source')).not.toBeInTheDocument()
  })

  it('loads the human review queue through the status-filtered case API', async () => {
    render(<App />)

    await waitFor(() => {
      expect(client.getCases).toHaveBeenCalledWith({ status: 'needs_human_review' })
    })
  })

  it('renders overview content inside distinct section blocks with readable grouping', async () => {
    const { container } = render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))
    await screen.findByRole('heading', { name: '系统总览' })

    expect(container.querySelectorAll('[data-section-block="true"]').length).toBeGreaterThanOrEqual(3)
  })

  it('renders the P6 observability summary on the overview', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))

    expect(await screen.findByText('P6 观测摘要')).toBeInTheDocument()
    expect(screen.getByText('动作失败率')).toBeInTheDocument()
    expect(screen.getByText('12.5%')).toBeInTheDocument()

    await waitFor(() => {
      expect(client.getObservabilitySummary).toHaveBeenCalled()
    })
  })

  it('renders case review visibility and allows triggering review refresh', async () => {
    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-001',
        primary_event_id: 'event-001',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-07T09:00:00Z',
        updated_at: '2026-04-07T09:05:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])
    vi.mocked(client.getCase).mockResolvedValue({
      case_id: 'case-001',
      primary_event_id: 'event-001',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge1'],
      opened_at: '2026-04-07T09:00:00Z',
      updated_at: '2026-04-07T09:05:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
      correlation_summary: buildCorrelationSummary('case-001', ['edge1']),
      events: [],
      timeline: [],
      review: {
        decision: 'request_more_context',
      },
    })
    vi.mocked(client.getCorrections).mockResolvedValue([
      {
        record_id: 'corr-001',
        case_id: 'case-001',
        event_id: 'event-001',
        edge_id: 'edge1',
        flow_id: 'flow-001',
        edge_label: 'Botnet',
        edge_confidence: 0.76,
        central_label: 'C2-old',
        central_confidence: 0.91,
        correction_reason: 'Cross-edge evidence contradicts local label',
        initial_evidence_summary: {},
        retrieved_context_summary: {},
        model_versions: {},
        review_status: 'confirmed',
        created_at: '2026-04-07T09:05:00Z',
      },
      {
        record_id: 'corr-002',
        case_id: 'case-001',
        event_id: 'event-001',
        edge_id: 'edge1',
        flow_id: 'flow-001',
        edge_label: 'Botnet',
        edge_confidence: 0.76,
        central_label: 'C2-latest',
        central_confidence: 0.95,
        correction_reason: 'Cross-edge evidence confirms newer correction',
        initial_evidence_summary: {},
        retrieved_context_summary: {},
        model_versions: {},
        review_status: 'confirmed',
        created_at: '2026-04-07T09:08:00Z',
      },
    ])

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByText(/case-001/)).toBeInTheDocument()
    expect((await screen.findAllByText(/request_more_context/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText('纠错记录 2')).length).toBeGreaterThan(0)
    expect(await screen.findByText('最近纠错标签: C2-latest')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '刷新并触发复核' }))

    await waitFor(() => {
      expect(client.triggerCaseReview).toHaveBeenCalledWith('case-001')
      expect(client.getCase).toHaveBeenCalledWith('case-001')
    })
  })

  it('keeps case rows visible while selected case detail is loading', async () => {
    const secondCaseLoad = createDeferred<Awaited<ReturnType<typeof client.getCase>>>()

    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-001',
        primary_event_id: 'event-001',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-07T09:00:00Z',
        updated_at: '2026-04-07T09:05:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
      {
        case_id: 'case-002',
        primary_event_id: 'event-002',
        status: 'awaiting_context',
        priority: 'medium',
        edge_ids: ['edge2'],
        opened_at: '2026-04-07T09:01:00Z',
        updated_at: '2026-04-07T09:06:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])

    vi.mocked(client.getCase)
      .mockResolvedValueOnce({
        case_id: 'case-001',
        primary_event_id: 'event-001',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-07T09:00:00Z',
        updated_at: '2026-04-07T09:05:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
        correlation_summary: buildCorrelationSummary('case-001', ['edge1']),
        events: [],
        timeline: [],
        review: { decision: 'request_more_context' },
      })
      .mockReturnValueOnce(secondCaseLoad.promise)

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByRole('button', { name: /case-001/i })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /case-002/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /case-002/i }))

    expect(await screen.findByText('案件加载中...')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-001/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-002/i })).toBeInTheDocument()
  })

  it('keeps case rows visible when selected case detail fails to load', async () => {
    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-001',
        primary_event_id: 'event-001',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-07T09:00:00Z',
        updated_at: '2026-04-07T09:05:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
      {
        case_id: 'case-002',
        primary_event_id: 'event-002',
        status: 'awaiting_context',
        priority: 'medium',
        edge_ids: ['edge2'],
        opened_at: '2026-04-07T09:01:00Z',
        updated_at: '2026-04-07T09:06:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])

    vi.mocked(client.getCase).mockImplementation(async (caseId) => {
      if (caseId === 'case-001') {
        return {
          case_id: 'case-001',
          primary_event_id: 'event-001',
          status: 'investigating',
          priority: 'high',
          edge_ids: ['edge1'],
          opened_at: '2026-04-07T09:00:00Z',
          updated_at: '2026-04-07T09:05:00Z',
          final_label: null,
          final_confidence: null,
          resolution_reason: null,
          correlation_summary: buildCorrelationSummary('case-001', ['edge1']),
          events: [],
          timeline: [],
          review: { decision: 'request_more_context' },
        }
      }
      throw new Error('Case detail unavailable')
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByRole('button', { name: /case-001/i })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /case-002/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /case-002/i }))

    expect(await screen.findByText('Case detail unavailable')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-001/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-002/i })).toBeInTheDocument()
  })

  it('loads the control plane, selects an edge, and supports manual analyses', async () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))

    await waitFor(() => {
      expect(client.getEdges).toHaveBeenCalled()
      expect(client.getLatestEdgeReport).toHaveBeenCalledWith('edge1')
      expect(client.getEdgeReports).toHaveBeenCalledWith('edge1')
    })

    expect(screen.getAllByText('Edge 1').length).toBeGreaterThan(0)
    expect((await screen.findAllByText('2 threats detected on edge1')).length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '选择 Edge 2' }))

    await waitFor(() => {
      expect(client.getLatestEdgeReport).toHaveBeenCalledWith('edge2')
    })

    fireEvent.click(screen.getByRole('button', { name: '触发单 edge 分析' }))
    fireEvent.click(screen.getByRole('button', { name: '触发网络研判' }))

    await waitFor(() => {
      expect(client.startEdgeAnalysis).toHaveBeenCalledWith('edge2')
      expect(client.startNetworkAnalysis).toHaveBeenCalledTimes(1)
    })

    expect(screen.getByText('Escalate edge1 for human review')).toBeInTheDocument()
  })

  it('shows central reporting details and supports switching edge report history', async () => {
    render(<App />)

    await waitFor(() => {
      expect(client.getEdgeReports).toHaveBeenCalledWith('edge1')
    })

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    fireEvent.click(screen.getByRole('button', { name: /中心上报/ }))
    expect(screen.getByText('uploaded')).toBeInTheDocument()
    expect(screen.getAllByText('edge1-report-001').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: /历史报告/ }))

    fireEvent.click(screen.getByRole('button', { name: /edge1-report-000/ }))
    fireEvent.click(screen.getByRole('button', { name: /中心上报/ }))

    await waitFor(() => {
      expect(screen.getByText('edge1-task-000')).toBeInTheDocument()
    })

    expect(screen.getByText('failed')).toBeInTheDocument()
    expect(screen.getByText('central-agent timeout')).toBeInTheDocument()
  })

  it('loads demo samples and supports the demo workspace source', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([
      {
        id: 'dns-tunnel',
        filename: 'dns-tunnel.pcapng',
        display_name: 'DNS 隧道外联',
        size_bytes: 524_288,
      },
    ])
    vi.mocked(client.startDemoDetection).mockResolvedValue({
      status: 'accepted',
      task_id: 'demo-task-100',
      message: '演示任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'demo-task-100',
      status: 'completed',
      stage: 'completed',
      progress: 100,
      message: '演示检测完成',
    })
    vi.mocked(client.getTaskResult).mockResolvedValue({
      meta: {
        task_id: 'demo-task-100',
        timestamp: '2026-04-04T12:00:00Z',
        agent_version: 'agent-v1',
        processing_time_ms: 5100,
      },
      statistics: {
        total_packets: 8192,
        total_flows: 144,
        normal_flows_dropped: 144,
        anomaly_flows_detected: 0,
        svm_filter_rate: '100.0%',
        bandwidth_reduction: '11.4x',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 4_194_304,
        json_output_size_bytes: 393_216,
        bandwidth_saved_percent: 90.6,
      },
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(1)
    })

    fireEvent.click(screen.getByRole('button', { name: '选择 DNS 隧道外联 演示样本' }))
    fireEvent.click(screen.getByRole('button', { name: '启动演示检测' }))

    await waitFor(() => {
      expect(client.startDemoDetection).toHaveBeenCalledWith(
        'dns-tunnel',
        expect.any(String),
        false,
        expect.any(Array),
        expect.any(AbortSignal),
      )
      expect(client.getTaskStatus).toHaveBeenCalledWith('demo-task-100', expect.any(AbortSignal))
      expect(client.getTaskResult).toHaveBeenCalledWith('demo-task-100', expect.any(AbortSignal))
    })

    expect(screen.getAllByText(/演示检测完成/).length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(screen.getByText('归档总览')).toBeInTheDocument()
    expect(screen.getByText('归档状态')).toBeInTheDocument()
    expect(screen.getByText('已归档')).toBeInTheDocument()
    expect(screen.getByText('异常威胁')).toBeInTheDocument()
    expect(screen.getByText('demo-task-100')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /威胁证据/ }))

    expect(screen.getByText('零威胁归档')).toBeInTheDocument()
    expect(screen.getByText(/本次样本未检测到异常候选/)).toBeInTheDocument()
  })

  it('uses only currently available single-edge targets for demo dispatch', async () => {
    vi.mocked(client.getEdges).mockResolvedValue([
      {
        edge_id: 'edge1',
        display_name: 'Edge 1',
        status: 'online',
        location: 'Singapore Rack A',
        last_reported_at: '2026-04-07T08:00:00Z',
        threat_count: 2,
        risk_level: 'high',
      },
    ])
    vi.mocked(client.getDemoSamples).mockResolvedValue([
      {
        id: 'tinba',
        filename: 'tinba.pcap',
        display_name: 'Tinba',
        size_bytes: 524_288,
      },
    ])
    vi.mocked(client.startDemoDetection).mockResolvedValue({
      status: 'accepted',
      task_id: 'demo-task-edge1',
      message: '演示任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'demo-task-edge1',
      status: 'completed',
      stage: 'completed',
      progress: 100,
      message: '演示检测完成',
    })
    vi.mocked(client.getTaskResult).mockResolvedValue({
      meta: {
        task_id: 'demo-task-edge1',
        timestamp: '2026-04-19T12:00:00Z',
        agent_version: 'agent-v1',
        processing_time_ms: 5100,
      },
      statistics: {
        total_packets: 8192,
        total_flows: 144,
        normal_flows_dropped: 144,
        anomaly_flows_detected: 0,
        svm_filter_rate: '100.0%',
        bandwidth_reduction: '11.4x',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 4_194_304,
        json_output_size_bytes: 393_216,
        bandwidth_saved_percent: 90.6,
      },
    })
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(1)
    })

    expect(screen.getByText(/当前部署仅有 1 个可用 edge/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: '选择 Tinba 演示样本' }))
    fireEvent.click(screen.getByRole('button', { name: '启动演示检测' }))

    await waitFor(() => {
      expect(client.startDemoDetection).toHaveBeenCalledWith(
        'tinba',
        'edge1',
        true,
        ['edge1'],
        expect.any(AbortSignal),
      )
    })
  })

  it('shows the demo empty state when the sample library is empty', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    expect(await screen.findByText('暂无可用演示样本')).toBeInTheDocument()
  })

  it('recovers demo sample loading after reset invalidates an in-flight request', async () => {
    let firstLoadAborted = false
    vi.mocked(client.getDemoSamples)
      .mockImplementationOnce((signal?: AbortSignal) => new Promise((_, reject) => {
        signal?.addEventListener('abort', () => {
          firstLoadAborted = true
          reject(new DOMException('The operation was aborted.', 'AbortError'))
        })
      }))
      .mockResolvedValueOnce([
        {
          id: 'dns-tunnel',
          filename: 'dns-tunnel.pcapng',
          display_name: 'DNS 隧道外联',
          size_bytes: 524_288,
        },
      ])

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    expect(screen.getByText('演示样本加载中...')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '重置当前任务态' }))

    await waitFor(() => {
      expect(firstLoadAborted).toBe(true)
    })

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(2)
    })

    expect(await screen.findByRole('button', { name: '选择 DNS 隧道外联 演示样本' })).toBeInTheDocument()
    expect(screen.queryByText('过期样本')).not.toBeInTheDocument()
  })

  it('retries demo sample loading after a transient failure through normal workspace flow', async () => {
    vi.mocked(client.getDemoSamples)
      .mockRejectedValueOnce(new Error('演示样本加载失败'))
      .mockResolvedValueOnce([
        {
          id: 'http-beacon',
          filename: 'http-beacon.pcap',
          display_name: 'HTTP Beacon 回连',
          size_bytes: 262_144,
        },
      ])

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    expect((await screen.findAllByText('演示样本加载失败')).length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '重置当前任务态' }))
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))

    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(2)
    })

    expect(await screen.findByRole('button', { name: '选择 HTTP Beacon 回连 演示样本' })).toBeInTheDocument()
  })

  it('shows the theater section by default and allows switching shell sections', () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])

    render(<App />)

    expect(screen.getByRole('navigation', { name: '主导航' })).toBeInTheDocument()
    expect(screen.getByTestId('page-header')).toHaveTextContent('协同态势')
    expect(screen.getByRole('button', { name: '协同态势' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '系统总览' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '检测工作台' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '威胁归档' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    expect(screen.getByRole('heading', { name: '上传检测样本' })).toBeInTheDocument()
    expect(screen.getByTestId('page-header')).toHaveTextContent('检测工作台')

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(screen.getByTestId('page-header')).toHaveTextContent('威胁归档')
    expect(screen.getByRole('heading', { name: '结果归档' })).toBeInTheDocument()
  })

  it('submits a pcap sample and renders the completed archive', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-100',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-100',
      status: 'completed',
      stage: 'completed',
      progress: 100,
      message: '检测完成',
    })
    vi.mocked(client.getTaskResult).mockResolvedValue({
      meta: {
        task_id: 'task-100',
        timestamp: '2026-04-04T12:00:00Z',
        agent_version: 'agent-v1',
        processing_time_ms: 5100,
      },
      statistics: {
        total_packets: 8192,
        total_flows: 144,
        normal_flows_dropped: 138,
        anomaly_flows_detected: 6,
        svm_filter_rate: '95.8%',
        bandwidth_reduction: '11.4x',
      },
      threats: [
        {
          id: 'threat-100',
          five_tuple: {
            src_ip: '10.0.0.10',
            src_port: 443,
            dst_ip: '10.0.0.30',
            dst_port: 59212,
            protocol: 'TCP',
          },
          classification: {
            primary_label: 'Exfiltration',
            secondary_label: 'HTTP POST',
            confidence: 0.96,
            model: 'llm-analyst',
          },
          flow_metadata: {
            start_time: '2026-04-04T12:00:00Z',
            end_time: '2026-04-04T12:00:05Z',
            packet_count: 17,
            byte_count: 6144,
            avg_packet_size: 361.4,
          },
          token_info: {
            token_count: 144,
            truncated: false,
          },
        },
      ],
      metrics: {
        original_pcap_size_bytes: 4_194_304,
        json_output_size_bytes: 393_216,
        bandwidth_saved_percent: 90.6,
      },
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'trace.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(client.uploadPcap).toHaveBeenCalledWith(file, expect.any(AbortSignal))
      expect(client.getTaskStatus).toHaveBeenCalledWith('task-100', expect.any(AbortSignal))
      expect(client.getTaskResult).toHaveBeenCalledWith('task-100', expect.any(AbortSignal))
    })

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    const archiveSummary = screen.getByRole('region', { name: '归档总览' })

    expect(archiveSummary).toHaveTextContent('归档状态')
    expect(archiveSummary).toHaveTextContent('待复核')
    expect(archiveSummary).toHaveTextContent('异常威胁')
    expect(archiveSummary).toHaveTextContent('6')
    expect(screen.getByText('2 threats detected on edge1')).toBeInTheDocument()
    expect(screen.getByText('任务编号')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: '威胁证据' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /威胁证据/ }))

    const archiveEvidence = screen.getByRole('region', { name: '威胁证据' })
    expect(archiveEvidence).toHaveTextContent('源 IP')
    expect(archiveEvidence).toHaveTextContent('Token')
    expect(archiveEvidence).toHaveTextContent('HTTP POST')
    expect(archiveEvidence).toHaveTextContent('10.0.0.10')
    expect(archiveEvidence).toHaveTextContent('443')
    expect(archiveEvidence).toHaveTextContent('10.0.0.30')
    expect(archiveEvidence).toHaveTextContent('59212')
    expect(archiveEvidence).toHaveTextContent('TCP')
    expect(archiveEvidence).toHaveTextContent('144')
    expect(await screen.findByText('Exfiltration')).toBeInTheDocument()
    expect(screen.getAllByText('90.6%').length).toBeGreaterThan(0)
  })

  it('renders a zero-threat completed archive after normal upload', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-101',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-101',
      status: 'completed',
      stage: 'completed',
      progress: 100,
      message: '检测完成',
    })
    vi.mocked(client.getTaskResult).mockResolvedValue({
      meta: {
        task_id: 'task-101',
        timestamp: '2026-04-04T12:10:00Z',
        agent_version: 'agent-v1',
        processing_time_ms: 3200,
      },
      statistics: {
        total_packets: 4096,
        total_flows: 120,
        normal_flows_dropped: 120,
        anomaly_flows_detected: 0,
        svm_filter_rate: '100.0%',
        bandwidth_reduction: '12.0x',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 2_097_152,
        json_output_size_bytes: 131_072,
        bandwidth_saved_percent: 93.8,
      },
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'zero-threat.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(client.uploadPcap).toHaveBeenCalledWith(file, expect.any(AbortSignal))
      expect(client.getTaskStatus).toHaveBeenCalledWith('task-101', expect.any(AbortSignal))
      expect(client.getTaskResult).toHaveBeenCalledWith('task-101', expect.any(AbortSignal))
    })

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    const archiveSummary = screen.getByRole('region', { name: '归档总览' })

    expect(archiveSummary).toHaveTextContent('归档状态')
    expect(archiveSummary).toHaveTextContent('已归档')
    expect(archiveSummary).toHaveTextContent('异常威胁')
    expect(archiveSummary).toHaveTextContent('0')
    fireEvent.click(screen.getByRole('button', { name: /威胁证据/ }))
    const archiveEvidence = screen.getByRole('region', { name: '威胁证据' })
    expect(archiveEvidence).toHaveTextContent('零威胁归档')
    expect(archiveEvidence).toHaveTextContent('本次样本未检测到异常候选')
  })

  it('renders a sparse anomaly fallback when detection statistics report anomalies without threat details', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-102',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-102',
      status: 'completed',
      stage: 'completed',
      progress: 100,
      message: '检测完成',
    })
    vi.mocked(client.getTaskResult).mockResolvedValue({
      meta: {
        task_id: 'task-102',
        timestamp: '2026-04-04T12:20:00Z',
        agent_version: 'agent-v1',
        processing_time_ms: 4100,
      },
      statistics: {
        total_packets: 5120,
        total_flows: 160,
        normal_flows_dropped: 156,
        anomaly_flows_detected: 4,
        svm_filter_rate: '97.5%',
        bandwidth_reduction: '9.8x',
      },
      threats: [],
      metrics: {
        original_pcap_size_bytes: 3_145_728,
        json_output_size_bytes: 262_144,
        bandwidth_saved_percent: 89.4,
      },
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'sparse-result.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(client.uploadPcap).toHaveBeenCalledWith(file, expect.any(AbortSignal))
      expect(client.getTaskStatus).toHaveBeenCalledWith('task-102', expect.any(AbortSignal))
      expect(client.getTaskResult).toHaveBeenCalledWith('task-102', expect.any(AbortSignal))
    })

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    const archiveSummary = screen.getByRole('region', { name: '归档总览' })

    expect(archiveSummary).toHaveTextContent('待复核')
    expect(archiveSummary).toHaveTextContent('4')
    fireEvent.click(screen.getByRole('button', { name: /威胁证据/ }))
    const archiveEvidence = screen.getByRole('region', { name: '威胁证据' })
    expect(archiveEvidence).toHaveTextContent('威胁明细待补充')
    expect(archiveEvidence).toHaveTextContent('已检出异常，但当前结果未返回详细威胁记录')
    expect(archiveEvidence).not.toHaveTextContent('零威胁归档')
  })

  it('ignores stale upload completion after reset', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    const uploadDeferred = createDeferred<Awaited<ReturnType<typeof client.uploadPcap>>>()
    vi.mocked(client.uploadPcap).mockReturnValue(uploadDeferred.promise)

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'delayed.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))
    fireEvent.click(screen.getByRole('button', { name: '重置当前任务态' }))

    uploadDeferred.resolve({
      status: 'accepted',
      task_id: 'late-task',
      message: '迟到任务',
    })

    await waitFor(() => {
      expect(client.getTaskStatus).not.toHaveBeenCalled()
    })

    expect(screen.getByTestId('page-header')).toHaveTextContent('系统总览')
    expect(screen.getByTestId('page-header')).toHaveTextContent('等待接收新的流量样本与任务上下文。')
    expect(screen.queryByText('迟到任务')).not.toBeInTheDocument()
  })

  it('uses the current edge inventory for uploaded task topology instead of hardcoding edge1', async () => {
    vi.mocked(client.getEdges).mockResolvedValue([
      {
        edge_id: 'gateway-a',
        display_name: 'Gateway A',
        status: 'online',
        location: 'Lab',
        last_reported_at: '2026-04-21T10:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
    ])
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-upload-topology',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-upload-topology',
      status: 'active',
      stage: 'flow_sketch',
      progress: 18,
      overall_progress: 18,
      stage_progress: 40,
      stage_counters: { packets_ingested: 640, total_packets: 4096 },
      message: '正在构建流草图',
      last_progress_at: new Date().toISOString(),
    })

    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('1 个 edge 在线视图')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'gateway-a.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(client.getTaskStatus).toHaveBeenCalledWith('task-upload-topology', expect.any(AbortSignal))
    })

    const nodeLane = screen.getByLabelText('node-progress-lane')
    expect(within(nodeLane).getByText('gateway-a')).toBeInTheDocument()
    expect(within(nodeLane).queryByText('edge1')).not.toBeInTheDocument()
  })

  it('aborts an in-flight upload when reset is clicked', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    let uploadAborted = false
    vi.mocked(client.uploadPcap).mockImplementation(
      (_file: File, signal?: AbortSignal) => new Promise((_, reject) => {
        signal?.addEventListener('abort', () => {
          uploadAborted = true
          reject(new DOMException('The operation was aborted.', 'AbortError'))
        })
      }),
    )

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'abort-me.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))
    fireEvent.click(screen.getByRole('button', { name: '重置当前任务态' }))

    await waitFor(() => {
      expect(uploadAborted).toBe(true)
    })

    expect(screen.getByTestId('page-header')).toHaveTextContent('系统总览')
    expect(client.getTaskStatus).not.toHaveBeenCalled()
  })

  it('surfaces failed workflow state after a task failure', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-failed',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-failed',
      status: 'failed',
      stage: 'failed',
      progress: 100,
      message: '检测链路中断',
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'failed.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(screen.getAllByText('检测链路中断').length).toBeGreaterThan(0)
    })

    expect(screen.getAllByText('异常终止').length).toBeGreaterThan(0)
    expect(screen.getAllByText('流程中断').length).toBeGreaterThan(0)
    expect(screen.getByText('本次任务未能完成，需要重新提交样本。')).toBeInTheDocument()
    expect(within(screen.getByLabelText('active-task-rail')).queryByRole('button')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))

    expect(screen.getByLabelText('workflow-panel')).toHaveAttribute('data-stage', 'failed')
    expect(screen.getByLabelText('workflow-failed')).toHaveAttribute('data-state', 'failed')
  })

  it('keeps explicit failure reasons visible to the user', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-edge3-failed',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-edge3-failed',
      status: 'failed',
      stage: 'failed',
      progress: 100,
      message: '检测失败: edge3 不可达',
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'edge3-failed.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect((await screen.findAllByText(/检测失败: edge3 不可达/)).length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(screen.getAllByText(/edge3 不可达/).length).toBeGreaterThan(0)
  })

  it('does not render a completed archive snapshot for a failed task', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-archive-failed',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-archive-failed',
      status: 'failed',
      stage: 'failed',
      progress: 100,
      message: '检测失败: edge3 不可达',
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))

    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'archive-failed.pcap', { type: 'application/octet-stream' })

    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect((await screen.findAllByText(/检测失败: edge3 不可达/)).length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(screen.queryByRole('region', { name: '归档总览' })).not.toBeInTheDocument()
    expect(screen.queryByText('归档状态')).not.toBeInTheDocument()
    expect(screen.queryByText('已归档')).not.toBeInTheDocument()
    expect(screen.queryByText('待复核')).not.toBeInTheDocument()
  })

  it('renders stalled deep-analysis progress instead of a failed task', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-stalled-ui',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-stalled-ui',
      status: 'stalled',
      stage: 'deep_analysis',
      progress: 68,
      overall_progress: 68,
      stage_progress: 42,
      stage_counters: { completed: 21, total: 50, queued: 29, inflight: 2 },
      message: '当前阶段耗时偏长',
      last_progress_at: '2026-04-20T14:20:00Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'slow.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect(await screen.findByText(/当前阶段耗时偏长/)).toBeInTheDocument()
    expect(screen.getAllByText('深度分析').length).toBeGreaterThan(0)
    expect(screen.getByText('21 / 50')).toBeInTheDocument()
    expect(screen.queryByText('异常终止')).not.toBeInTheDocument()
  })

  it('shows a cluster card plus status-only cards for non-live broadcast edges', async () => {
    const freshHeartbeat = new Date().toISOString()
    vi.mocked(client.getEdges).mockResolvedValue([
      {
        edge_id: 'edge1',
        display_name: 'Edge 1',
        status: 'online',
        location: 'A',
        last_reported_at: '2026-04-21T10:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
      {
        edge_id: 'edge2',
        display_name: 'Edge 2',
        status: 'online',
        location: 'B',
        last_reported_at: '2026-04-21T10:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
      {
        edge_id: 'edge3',
        display_name: 'Edge 3',
        status: 'online',
        location: 'C',
        last_reported_at: '2026-04-21T10:00:00Z',
        threat_count: 0,
        risk_level: 'low',
      },
    ])
    vi.mocked(client.getDemoSamples).mockResolvedValue([
      {
        id: 'tinba',
        filename: 'tinba.pcap',
        display_name: 'Tinba',
        size_bytes: 524_288,
      },
    ])
    vi.mocked(client.startDemoDetection).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-broadcast',
      message: '演示任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-broadcast',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 124, total_windows: 270, queued: 146, inflight: 0 },
      message: '深度分析处理中',
      last_progress_at: freshHeartbeat,
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))
    await waitFor(() => {
      expect(client.getDemoSamples).toHaveBeenCalledTimes(1)
    })
    fireEvent.click(screen.getByRole('checkbox', { name: /广播对比模式/i }))
    fireEvent.click(screen.getByRole('button', { name: /tinba/i }))
    fireEvent.click(screen.getByRole('button', { name: /启动演示检测/ }))

    expect(await screen.findByText('edge cluster')).toBeInTheDocument()
    expect(screen.getAllByText('edge2').length).toBeGreaterThan(0)
    expect(screen.getAllByText('等待同步').length).toBeGreaterThan(0)
  })

  it('renders a stalled state when the heartbeat is older than the grace window', async () => {
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-stale-heartbeat',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-stale-heartbeat',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 124, total_windows: 270, queued: 146, inflight: 0 },
      message: '深度分析处理中',
      last_progress_at: '2026-04-20T10:00:00Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'stale-heartbeat.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect((await screen.findAllByText('进度停滞')).length).toBeGreaterThan(0)
    await waitFor(() => {
      const stageColumn = screen.getByLabelText('stage-progress-column')
      const stalledStageCard = stageColumn.querySelector('article[data-status="stalled"]')
      expect(stalledStageCard).not.toBeNull()
      expect(stalledStageCard).toHaveTextContent('等待心跳恢复')
      expect(stalledStageCard).toHaveTextContent('超过阈值未刷新')
    })
  })

  it('renders real per-stage progress instead of fixed 50 or 75 percent', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-stage-progress',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-stage-progress',
      status: 'active',
      stage: 'svm_prefilter',
      progress: 31,
      overall_progress: 31,
      stage_progress: 12,
      stage_counters: { processed: 120, total: 950 },
      message: 'SVM 粗筛中',
      last_progress_at: '2026-04-20T14:21:00Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'progress.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect(await screen.findByText('12%')).toBeInTheDocument()
    expect(screen.getByText('120 / 950')).toBeInTheDocument()
  })

  it('renders backend flow reconstruction stage as an active workflow phase', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-flow-reconstruction',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-flow-reconstruction',
      status: 'active',
      stage: 'flow_reconstruction',
      progress: 24,
      overall_progress: 24,
      stage_progress: 66,
      stage_counters: { processed: 44, total: 80 },
      message: '正在重建流',
      last_progress_at: '2026-04-20T14:21:00Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'flow-reconstruction.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    expect(await screen.findByText('流重建')).toBeInTheDocument()
    expect(screen.getByText('66%')).toBeInTheDocument()
    expect(screen.queryByText('待命队列')).not.toBeInTheDocument()
  })

  it('keeps uploaded filenames visible in the active task rail while polling', async () => {
    vi.mocked(client.getDemoSamples).mockResolvedValue([])
    vi.mocked(client.uploadPcap).mockResolvedValue({
      status: 'accepted',
      task_id: 'task-live',
      message: '任务已创建',
    })
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-live',
      status: 'active',
      stage: 'flow_sketch',
      progress: 18,
      overall_progress: 18,
      stage_progress: 40,
      stage_counters: { packets_ingested: 640, total_packets: 4096 },
      message: '正在构建流草图',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'live-upload.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

    await waitFor(() => {
      expect(client.getTaskStatus).toHaveBeenCalledWith('task-live', expect.any(AbortSignal))
    })

    expect(within(screen.getByLabelText('active-task-rail')).getByText('live-upload.pcap')).toBeInTheDocument()
    expect(within(screen.getByLabelText('active-task-rail')).queryByText('task-live')).not.toBeInTheDocument()
  })

  it('filters cases by edge and starts scoped network analysis without losing selection', async () => {
    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-001',
        primary_event_id: 'event-001',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-14T10:00:00Z',
        updated_at: '2026-04-14T10:05:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
      {
        case_id: 'case-002',
        primary_event_id: 'event-002',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge2', 'edge3'],
        opened_at: '2026-04-14T10:01:00Z',
        updated_at: '2026-04-14T10:06:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])
    vi.mocked(client.getCase).mockResolvedValue({
      case_id: 'case-002',
      primary_event_id: 'event-002',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge2', 'edge3'],
      opened_at: '2026-04-14T10:01:00Z',
      updated_at: '2026-04-14T10:06:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
      correlation_summary: {
        case_id: 'case-002',
        event_count: 2,
        edge_count: 2,
        edge_ids: ['edge2', 'edge3'],
        label_counts: { Botnet: 2 },
        cross_edge_signal_count: 1,
        cross_edge_signals: [
          {
            signal_type: 'shared_ioc',
            signal_key: 'ioc',
            signal_value: 'dns:bad.example',
            edge_ids: ['edge2', 'edge3'],
            event_ids: ['event-002', 'event-003'],
            source_paths: ['event.lightweight_evidence.iocs[]'],
          },
        ],
        time_window: {
          first_reported_at: '2026-04-14T10:01:00Z',
          last_reported_at: '2026-04-14T10:03:00Z',
          window_seconds: 120,
        },
      },
      events: [],
      timeline: [],
      review: { decision: 'request_more_context', review_scope: 'cross_edge', signal_count: 1 },
    })
    vi.mocked(client.startNetworkAnalysis).mockResolvedValue({
      analysis_id: 'network-analysis-502',
      generated_at: '2026-04-14T11:00:00Z',
      summary: {
        edge_count: 1,
        edges_with_alerts: 1,
        total_threats: 2,
        highest_risk_edge: 'edge2',
        recommended_action: 'Review edge2 first',
      },
      edges: [
        {
          edge_id: 'edge2',
          display_name: 'Edge 2',
          threat_count: 2,
          risk_level: 'high',
          generated_at: '2026-04-14T10:58:00Z',
        },
      ],
    })

    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByRole('button', { name: /case-001/i })).toBeInTheDocument()
    fireEvent.click(await screen.findByRole('button', { name: '按 edge2 筛选案件' }))
    expect(screen.queryByRole('button', { name: /case-001/i })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-002/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '系统总览' }))
    fireEvent.click(screen.getByRole('button', { name: '仅分析当前 edge' }))
    fireEvent.click(screen.getByRole('button', { name: '触发网络研判' }))

    await waitFor(() => {
      expect(client.startNetworkAnalysis).toHaveBeenCalledWith({ edge_ids: ['edge2'] })
    })

    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))
    expect(screen.getByText(/dns:bad\.example/)).toBeInTheDocument()
  })

  it('keeps filtered case rows visible when detail refresh fails and still shows the last known correlation context', async () => {
    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-010',
        primary_event_id: 'event-010',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge2', 'edge3'],
        opened_at: '2026-04-14T10:10:00Z',
        updated_at: '2026-04-14T10:15:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])
    vi.mocked(client.getCase)
      .mockResolvedValueOnce({
        case_id: 'case-010',
        primary_event_id: 'event-010',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge2', 'edge3'],
        opened_at: '2026-04-14T10:10:00Z',
        updated_at: '2026-04-14T10:15:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
        correlation_summary: {
          case_id: 'case-010',
          event_count: 2,
          edge_count: 2,
          edge_ids: ['edge2', 'edge3'],
          label_counts: { Botnet: 2 },
          cross_edge_signal_count: 1,
          cross_edge_signals: [
            {
              signal_type: 'shared_identity',
              signal_key: 'host_id',
              signal_value: 'host_id:workstation-7',
              edge_ids: ['edge2', 'edge3'],
              event_ids: ['event-010', 'event-011'],
              source_paths: ['event.identity.host_id'],
            },
          ],
          time_window: {
            first_reported_at: '2026-04-14T10:10:00Z',
            last_reported_at: '2026-04-14T10:13:00Z',
            window_seconds: 180,
          },
        },
        events: [],
        timeline: [],
        review: { decision: 'confirm', review_scope: 'cross_edge', signal_count: 1 },
      })
      .mockRejectedValueOnce(new Error('Case detail unavailable'))

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByText('host_id:workstation-7')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '刷新并触发复核' }))

    expect(await screen.findByText('Case detail unavailable')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-010/i })).toBeInTheDocument()
    expect(screen.getByText('host_id:workstation-7')).toBeInTheDocument()
  })

  it('does not show a previous case snapshot while a different case is loading', async () => {
    const secondCaseLoad = createDeferred<Awaited<ReturnType<typeof client.getCase>>>()

    vi.mocked(client.getCases).mockResolvedValue([
      {
        case_id: 'case-101',
        primary_event_id: 'event-101',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-15T10:00:00Z',
        updated_at: '2026-04-15T10:02:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
      {
        case_id: 'case-202',
        primary_event_id: 'event-202',
        status: 'awaiting_context',
        priority: 'medium',
        edge_ids: ['edge2'],
        opened_at: '2026-04-15T10:01:00Z',
        updated_at: '2026-04-15T10:03:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
      },
    ])
    vi.mocked(client.getCase)
      .mockResolvedValueOnce({
        case_id: 'case-101',
        primary_event_id: 'event-101',
        status: 'investigating',
        priority: 'high',
        edge_ids: ['edge1'],
        opened_at: '2026-04-15T10:00:00Z',
        updated_at: '2026-04-15T10:02:00Z',
        final_label: null,
        final_confidence: null,
        resolution_reason: null,
        correlation_summary: buildCorrelationSummary('case-101', ['edge1'], ['dns:case-a.example']),
        events: [],
        timeline: [],
        review: { decision: 'request_more_context' },
      })
      .mockReturnValueOnce(secondCaseLoad.promise)

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '威胁归档' }))

    expect(await screen.findByText('案件 ID: case-101')).toBeInTheDocument()
    expect(screen.getByText('dns:case-a.example')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /case-202/i }))

    expect(await screen.findByText('案件加载中...')).toBeInTheDocument()
    expect(screen.queryByText('案件 ID: case-101')).not.toBeInTheDocument()
    expect(screen.queryByText('dns:case-a.example')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-101/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /case-202/i })).toBeInTheDocument()
  })
})
