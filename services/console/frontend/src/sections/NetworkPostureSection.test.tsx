import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { NetworkPostureSection } from './NetworkPostureSection'
import type { NetworkPostureRow } from '../lib/network-posture'
import type { EdgeLatestReport, DetectionResult } from '../types/api'

function makeReport(threatCount: number): DetectionResult {
  const threats = Array.from({ length: threatCount }, (_, i) => ({
    id: `t-${i}`,
    five_tuple: {
      src_ip: i === 0 ? '10.0.0.5' : '10.0.0.9',
      src_port: 40000 + i,
      dst_ip: '203.0.113.9',
      dst_port: 80,
      protocol: 'TCP',
    },
    classification: {
      primary_label: 'Exploit',
      secondary_label: '',
      confidence: 0.9,
      model: 'qwen',
    },
    flow_metadata: {
      start_time: '2026-01-01T00:00:00Z',
      end_time: '2026-01-01T00:00:05Z',
      packet_count: 10,
      byte_count: 2048,
      avg_packet_size: 204.8,
    },
    token_info: { token_count: 100, truncated: false },
  }))
  return {
    meta: { task_id: 'task-1', timestamp: '2026-01-01T00:00:00Z', agent_version: '1.0.0', processing_time_ms: 1000 },
    statistics: {
      total_packets: 1000,
      total_flows: 100,
      normal_flows_dropped: 70,
      anomaly_flows_detected: threatCount,
      svm_filter_rate: '70.00%',
      bandwidth_reduction: '0.0%',
    },
    threats,
    incidents: [],
    metrics: { original_pcap_size_bytes: 50000, json_output_size_bytes: 5000, bandwidth_saved_percent: 90 },
  }
}

function makeRow(overrides: Partial<NetworkPostureRow> = {}): NetworkPostureRow {
  return {
    edgeId: 'edge1',
    displayName: 'Edge One',
    status: 'online',
    riskLevel: 'high',
    threatCount: 3,
    incidentCount: 1,
    primaryLabel: 'Exploit',
    infectedHosts: ['10.0.0.5', '10.0.0.9'],
    latestReport: {
      edge_id: 'edge1',
      report_id: 'edge1-r1',
      generated_at: '2026-01-01T00:00:00Z',
      summary: { headline: 'h', risk_level: 'high', threat_count: 3, bandwidth_saved_percent: 90 },
      report: makeReport(3),
    } as EdgeLatestReport,
    ...overrides,
  }
}

describe('NetworkPostureSection', () => {
  it('renders loading state', () => {
    render(<NetworkPostureSection rows={[]} loading={true} error={null} />)
    expect(screen.getByText('全网态势加载中...')).toBeInTheDocument()
  })

  it('renders error state', () => {
    render(<NetworkPostureSection rows={[]} loading={false} error="拉取失败" />)
    expect(screen.getByText('拉取失败')).toBeInTheDocument()
  })

  it('renders empty state when no rows and not loading', () => {
    render(<NetworkPostureSection rows={[]} loading={false} error={null} />)
    expect(screen.getByText('暂无 edge 态势')).toBeInTheDocument()
  })

  it('renders summary band aggregating all edges', () => {
    const rows = [
      makeRow({ edgeId: 'edge1', threatCount: 3, infectedHosts: ['10.0.0.5', '10.0.0.9'] }),
      makeRow({ edgeId: 'edge2', threatCount: 2, infectedHosts: ['10.0.0.9', '10.0.0.2'], status: 'online' }),
    ]
    render(<NetworkPostureSection rows={rows} loading={false} error={null} />)
    // 在线 edge 数 = 2, 全网威胁 = 5, 去重感染主机 = 3
    const edgeTiles = screen.getAllByText('在线 edge')
    expect(edgeTiles[0].nextElementSibling).toHaveTextContent('2')
    const threatTiles = screen.getAllByText('全网威胁')
    expect(threatTiles[0].nextElementSibling).toHaveTextContent('5')
    const hostTiles = screen.getAllByText('感染主机')
    expect(hostTiles[0].nextElementSibling).toHaveTextContent('3')
  })

  it('renders an edge card with name, risk, threat count, infected hosts and primary label', () => {
    render(<NetworkPostureSection rows={[makeRow()]} loading={false} error={null} />)
    expect(screen.getByText('Edge One')).toBeInTheDocument()
    // primary label appears in the metric cell (and possibly in threat cards); assert at least one.
    expect(screen.getAllByText('Exploit').length).toBeGreaterThan(0)
    // infected hosts count of 2
    expect(screen.getByText('2 台')).toBeInTheDocument()
  })

  it('renders a no-alert edge with a calm marker', () => {
    render(
      <NetworkPostureSection
        rows={[makeRow({ threatCount: 0, incidentCount: 0, riskLevel: 'low', infectedHosts: [], primaryLabel: '正常' })]}
        loading={false}
        error={null}
      />,
    )
    expect(screen.getByText('未检出威胁')).toBeInTheDocument()
  })

  it('renders threat detail inline (default expanded) for an edge with a report', () => {
    render(<NetworkPostureSection rows={[makeRow()]} loading={false} error={null} />)
    // threat five-tuple src ip should be visible without clicking
    expect(screen.getAllByText('10.0.0.5').length).toBeGreaterThan(0)
  })
})
