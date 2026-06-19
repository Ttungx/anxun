import { describe, expect, it } from 'vitest'
import {
  buildCentralAgentState,
  buildEdgeNodeCards,
  deriveProgressHealth,
  summarizeStageCounters,
} from './workflowProgress'

describe('workflowProgress', () => {
  it('keeps only the live edge on a real progress bar in multi-edge mode', () => {
    const cards = buildEdgeNodeCards({
      targetEdgeIds: ['edge1', 'edge2', 'edge3'],
      liveEdgeId: 'edge2',
      overallProgress: 76,
      stageProgress: 45,
      stageLabel: '深度分析',
      taskStatus: 'active',
    })

    expect(cards).toEqual([
      {
        kind: 'cluster',
        label: 'edge cluster',
        meta: '1 live / 3 total',
        total: 3,
        liveCount: 1,
      },
      {
        kind: 'edge',
        label: 'edge1',
        progress: null,
        progressMode: 'status-only',
        status: 'waiting',
      },
      {
        kind: 'edge',
        label: 'edge2',
        progress: 45,
        progressMode: 'live',
        status: 'active',
      },
      {
        kind: 'edge',
        label: 'edge3',
        progress: null,
        progressMode: 'status-only',
        status: 'waiting',
      },
    ])
  })

  it('keeps non-live edges on waiting-sync labels when the live heartbeat is stalled', () => {
    const cards = buildEdgeNodeCards({
      targetEdgeIds: ['edge1', 'edge2', 'edge3'],
      liveEdgeId: 'edge2',
      overallProgress: 76,
      stageProgress: 45,
      stageLabel: '深度分析',
      taskStatus: 'stalled',
    })

    expect(cards[1]).toMatchObject({
      kind: 'edge',
      label: 'edge1',
      progress: null,
      progressMode: 'status-only',
      status: 'waiting',
    })
    expect(cards[3]).toMatchObject({
      kind: 'edge',
      label: 'edge3',
      progress: null,
      progressMode: 'status-only',
      status: 'waiting',
    })
  })

  it('keeps status-only edges honest for completed tasks without fabricating progress', () => {
    const cards = buildEdgeNodeCards({
      targetEdgeIds: ['edge1', 'edge2'],
      liveEdgeId: 'edge1',
      overallProgress: 100,
      stageProgress: 100,
      stageLabel: '结果归档',
      taskStatus: 'completed',
    })

    expect(cards[1]).toMatchObject({
      kind: 'edge',
      label: 'edge1',
      progress: 100,
      progressMode: 'live',
      status: 'done',
    })
    expect(cards[2]).toMatchObject({
      kind: 'edge',
      label: 'edge2',
      progress: null,
      progressMode: 'status-only',
      status: 'done',
    })
  })

  it('surfaces unknown task statuses instead of flattening them into pending', () => {
    const cards = buildEdgeNodeCards({
      targetEdgeIds: ['edge1', 'edge2'],
      liveEdgeId: 'edge1',
      overallProgress: 18,
      stageProgress: 40,
      stageLabel: '流草图',
      taskStatus: 'awaiting_context',
    })

    expect(cards[1]).toMatchObject({
      kind: 'edge',
      label: 'edge1',
      status: 'unknown',
    })
    expect(cards[2]).toMatchObject({
      kind: 'edge',
      label: 'edge2',
      status: 'unknown',
    })
  })

  it('treats a fresh heartbeat as slow-but-alive instead of stalled', () => {
    expect(
      deriveProgressHealth({
        taskStatus: 'active',
        lastProgressAt: '2026-04-21T10:00:00.000Z',
        now: '2026-04-21T10:00:18.000Z',
        heartbeatGraceMs: 30_000,
      }),
    ).toBe('slow')
  })

  it('treats a very fresh heartbeat as active', () => {
    expect(
      deriveProgressHealth({
        taskStatus: 'active',
        lastProgressAt: '2026-04-21T10:00:00.000Z',
        now: '2026-04-21T10:00:02.000Z',
        heartbeatGraceMs: 30_000,
      }),
    ).toBe('active')
  })

  it('marks missing heartbeats as stalled after the threshold', () => {
    expect(
      deriveProgressHealth({
        taskStatus: 'active',
        lastProgressAt: '2026-04-21T10:00:00.000Z',
        now: '2026-04-21T10:01:10.000Z',
        heartbeatGraceMs: 30_000,
      }),
    ).toBe('stalled')
  })

  it('maps central reporting metadata to a central-agent label', () => {
    expect(buildCentralAgentState({ stage: 'archive_report', centralReporting: null })).toMatchObject({
      label: '归档中',
      tone: 'active',
    })
  })

  it('treats stored central reporting status as complete', () => {
    expect(
      buildCentralAgentState({
        stage: 'completed',
        centralReporting: { status: 'stored' },
      }),
    ).toMatchObject({ label: '完成', tone: 'done' })
  })

  it('treats completed stage with no central reporting as complete', () => {
    expect(
      buildCentralAgentState({
        stage: 'completed',
        centralReporting: null,
      }),
    ).toMatchObject({ label: '完成', tone: 'done' })
  })

  it('prefers stored central reporting over archive_report stage state', () => {
    expect(
      buildCentralAgentState({
        stage: 'archive_report',
        centralReporting: { status: 'stored' },
      }),
    ).toMatchObject({ label: '完成', tone: 'done' })
  })

  it('summarizes packet ingestion counters with queue details', () => {
    expect(
      summarizeStageCounters({
        packets_ingested: 120,
        total_packets: 200,
        queued: 4,
        inflight: 2,
      }),
    ).toEqual(['120 / 200', '4 queued / 2 inflight'])
  })

  it('summarizes completed/total counters', () => {
    expect(
      summarizeStageCounters({
        completed: 8,
        total: 10,
      }),
    ).toEqual(['8 / 10'])
  })

  it('falls back to generic summary when no known counters exist', () => {
    expect(
      summarizeStageCounters({
        anomalies: 7,
        flows: 11,
      }),
    ).toEqual(['anomalies: 7 / flows: 11'])
  })
})
