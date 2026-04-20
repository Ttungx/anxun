import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { buildOverviewViewModel } from '../lib/view-models'
import { RecentActivitySection } from './RecentActivitySection'

describe('RecentActivitySection', () => {
  it('renders a stream health band for the current runtime snapshot', () => {
    render(
      <RecentActivitySection
        activeTask={{
          task_id: 'task-runtime',
          status: 'active',
          stage: 'flow_sketch',
          overall_progress: 18,
          stage_progress: 40,
          filename: 'recover.pcap',
          recoverable: true,
        }}
        status="active"
        stageLabel="流草图"
        stageDetail="归并轻量流统计，为粗筛建立工作单位。"
        stageProgress={40}
        overallProgress={18}
        stageCounters={{ packets_ingested: 640, total_packets: 4096 }}
        message="正在构建流草图"
        lastProgressAt="2026-04-20T15:10:00Z"
        streamHealth={[
          { label: '任务状态', value: 'active' },
          { label: '接管状态', value: '可恢复' },
          { label: '最近进展', value: '2026-04-20T15:10:00Z' },
        ]}
        pipelineItems={buildOverviewViewModel(null, {
          activeTask: {
            task_id: 'task-runtime',
            status: 'active',
            stage: 'flow_sketch',
            overall_progress: 18,
            stage_progress: 40,
            filename: 'recover.pcap',
            recoverable: true,
          },
          status: 'active',
          stage: 'flow_sketch',
          overallProgress: 18,
          stageProgress: 40,
          stageCounters: { packets_ingested: 640, total_packets: 4096 },
        }).pipeline}
        selectedEdgeReport={null}
        edgeReports={[]}
      />,
    )

    expect(screen.getByText('任务状态')).toBeInTheDocument()
    expect(screen.getByText('接管状态')).toBeInTheDocument()
    expect(screen.getByText('最近进展')).toBeInTheDocument()
    expect(screen.getByText('可恢复')).toBeInTheDocument()
  })
})
