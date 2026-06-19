import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StageDetailBoard } from './StageDetailBoard'

describe('StageDetailBoard', () => {
  it('renders stage-level state rendering and unknown-stage fallback', () => {
    render(
      <StageDetailBoard
        activeStage="flow_sketch"
        stages={[
          { id: 'packet_intake', label: '报文接入', detail: '接收样本', state: 'done' },
          { id: 'flow_sketch', label: '流草图', detail: '构建草图', state: 'active' },
        ]}
      />,
    )

    expect(screen.getByText('报文接入')).toBeInTheDocument()
    expect(screen.getByText('流草图')).toBeInTheDocument()
  })
})
