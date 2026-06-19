import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ProgressBoard } from './ProgressBoard'

describe('ProgressBoard', () => {
  it('renders overall progress, stage progress, and stalled hint separately', () => {
    render(
      <ProgressBoard
        overallProgress={72}
        stageProgress={36}
        stageLabel="深度分析"
        stageDetail="对可疑窗口执行语义分析与标签判定。"
        stageCounters={{ queued: 12, inflight: 2, completed: 18, total_windows: 30 }}
        status="stalled"
        message="当前阶段耗时偏长"
        lastProgressAt="2026-04-20T15:10:00Z"
      />,
    )

    expect(screen.getByText('72%')).toBeInTheDocument()
    expect(screen.getByText('36%')).toBeInTheDocument()
    expect(screen.getByText('12 queued / 2 inflight / 18 completed')).toBeInTheDocument()
  })

  it('keeps failure detail visible alongside the explicit failure reason', () => {
    render(
      <ProgressBoard
        overallProgress={100}
        stageProgress={100}
        stageLabel="流程中断"
        stageDetail="本次任务未能完成，需要重新提交样本。"
        stageCounters={{}}
        status="failed"
        message="检测链路中断"
      />,
    )

    expect(screen.getByText('任务失败')).toBeInTheDocument()
    expect(screen.getByText('检测链路中断')).toBeInTheDocument()
    expect(screen.getByText('本次任务未能完成，需要重新提交样本。')).toBeInTheDocument()
  })
})
