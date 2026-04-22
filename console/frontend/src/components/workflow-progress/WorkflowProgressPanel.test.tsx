import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { WorkflowProgressPanel } from './WorkflowProgressPanel'

describe('WorkflowProgressPanel', () => {
  it('renders stage cards and a multi-edge node lane with only one live progress bar', () => {
    render(
      <WorkflowProgressPanel
        summaryCards={[
          { label: '任务状态', value: '分析中' },
          { label: '当前阶段', value: '深度分析' },
          { label: '当前样本', value: 'tinba.pcap' },
          { label: '总体进度', value: '76%' },
        ]}
        stageCards={[
          { id: 'packet_intake', label: '报文接入', status: 'done', progress: 100, metrics: ['4096 / 4096'] },
          { id: 'deep_analysis', label: '深度分析', status: 'active', progress: 45, metrics: ['124 / 270', '146 queued / 0 inflight'], detail: '对可疑窗口执行语义分析与标签判定。' },
        ]}
        nodeCards={[
          { kind: 'cluster', label: 'edge cluster', meta: '3 个 edge 目标 / 1 个 live edge' },
          { kind: 'edge', label: 'edge1', status: 'waiting', progressMode: 'status-only' },
          { kind: 'edge', label: 'edge2', status: 'active', progressMode: 'live', progress: 45 },
          { kind: 'central', label: 'central-agent', statusLabel: '等待接收' },
        ]}
      />,
    )

    expect(screen.getByText('深度分析')).toBeInTheDocument()
    expect(screen.getByText('124 / 270')).toBeInTheDocument()
    expect(screen.getByText('edge cluster')).toBeInTheDocument()
    const nodeLane = screen.getByLabelText('node-progress-lane')
    expect(within(nodeLane).getByText('edge2')).toBeInTheDocument()
    expect(within(nodeLane).getByText('central-agent')).toBeInTheDocument()

    const edge1Card = within(nodeLane).getByText('edge1').closest('article')
    const edge2Card = within(nodeLane).getByText('edge2').closest('article')

    expect(edge1Card).not.toBeNull()
    expect(edge2Card).not.toBeNull()
    expect(edge1Card?.querySelector('[aria-hidden="true"]')).toBeNull()
    expect(edge1Card).toHaveTextContent('等待同步')
    expect(edge1Card).toHaveTextContent('仅展示状态，不占用实时进度条')
    expect(edge2Card?.querySelector('[aria-hidden="true"]')).not.toBeNull()
    expect(nodeLane.querySelectorAll('[aria-hidden="true"]')).toHaveLength(1)
  })

  it('renders a partial-failure label for non-live edges when completion is mixed', () => {
    render(
      <WorkflowProgressPanel
        summaryCards={[
          { label: '任务状态', value: '已完成' },
          { label: '当前阶段', value: '结果归档' },
          { label: '当前样本', value: 'tinba.pcap' },
          { label: '总体进度', value: '100%' },
        ]}
        stageCards={[
          { id: 'archive_report', label: '结果归档', status: 'done', progress: 100, detail: '检测完成，异常档案和压降摘要已生成。' },
        ]}
        nodeCards={[
          { kind: 'cluster', label: 'edge cluster', meta: '3 个 edge 目标 / 1 个 live edge' },
          { kind: 'edge', label: 'edge1', status: 'done', progressMode: 'live', progress: 100 },
          { kind: 'edge', label: 'edge2', status: 'partial', progressMode: 'status-only' },
          { kind: 'central', label: 'central-agent', statusLabel: '完成' },
        ]}
      />,
    )

    const nodeLane = screen.getByLabelText('node-progress-lane')
    const edge2Card = within(nodeLane).getByText('edge2').closest('article')

    expect(edge2Card).not.toBeNull()
    expect(edge2Card).toHaveTextContent('部分失败')
    expect(edge2Card?.querySelector('[aria-hidden="true"]')).toBeNull()
  })
})
