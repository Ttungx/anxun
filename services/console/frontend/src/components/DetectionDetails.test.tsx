import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { DetectionDetails } from './DetectionDetails'
import type { Incident, Threat } from '../types/api'

function makeThreat(overrides: Partial<Threat> = {}): Threat {
  return {
    id: 't-1',
    five_tuple: {
      src_ip: '10.0.0.4',
      src_port: 443,
      dst_ip: '10.0.0.7',
      dst_port: 55123,
      protocol: 'TCP',
    },
    classification: {
      primary_label: 'Botnet',
      secondary_label: 'Beacon',
      confidence: 0.91,
      model: 'llm-analyst',
    },
    flow_metadata: {
      start_time: '2026-04-04T12:00:00Z',
      end_time: '2026-04-04T12:00:02Z',
      packet_count: 14,
      byte_count: 4096,
      avg_packet_size: 292.5,
    },
    token_info: { token_count: 120, truncated: false },
    ...overrides,
  }
}

function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    incident_id: 'incident-001',
    headline: 'Suspicious activity toward 10.0.0.10:445',
    final_label: 'Suspicious',
    risk_level: 'high',
    supporting_threat_count: 5,
    supporting_threat_ids: ['t-1'],
    top_evidence_signals: ['dst_port_445'],
    primary_five_tuples: [],
    rationale: '5 related SMB exploit flows grouped together.',
    ...overrides,
  }
}

describe('DetectionDetails', () => {
  it('renders threat five-tuple, label, confidence and byte size', () => {
    render(<DetectionDetails threats={[makeThreat()]} />)

    expect(screen.getByText('Botnet')).toBeInTheDocument()
    expect(screen.getByText('10.0.0.4')).toBeInTheDocument()
    expect(screen.getByText('120')).toBeInTheDocument() // token count
    expect(screen.getByText('91%')).toBeInTheDocument() // confidence
  })

  it('renders incidents when provided', () => {
    render(
      <DetectionDetails threats={[makeThreat()]} incidents={[makeIncident()]} />,
    )

    expect(screen.getByText('Suspicious activity toward 10.0.0.10:445')).toBeInTheDocument()
    expect(screen.getAllByText('Suspicious').length).toBeGreaterThan(0)
    expect(screen.getByText('dst_port_445')).toBeInTheDocument()
  })

  it('shows zero-threat empty hint when no threats', () => {
    render(<DetectionDetails threats={[]} />)
    expect(screen.getByText('零威胁归档')).toBeInTheDocument()
  })

  it('shows custom empty hint text when provided', () => {
    render(
      <DetectionDetails
        threats={[]}
        emptyHint={{ title: '该节点无异常', detail: '本次未检测到威胁。' }}
      />,
    )
    expect(screen.getByText('该节点无异常')).toBeInTheDocument()
    expect(screen.getByText('本次未检测到威胁。')).toBeInTheDocument()
  })

  it('shows "details pending" hint when threatCount > 0 but no threat records', () => {
    render(<DetectionDetails threats={[]} threatCount={5} />)
    expect(screen.getByText('威胁明细待补充')).toBeInTheDocument()
  })
})
