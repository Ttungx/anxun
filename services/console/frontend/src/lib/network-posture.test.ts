import { describe, expect, it } from 'vitest'
import {
  buildNetworkPosture,
  sumNetworkPosture,
  type NetworkPostureRow,
} from './network-posture'
import type {
  EdgeLatestReport,
  EdgeSummary,
  DetectionResult,
  Incident,
  Threat,
} from '../types/api'

function makeEdge(overrides: Partial<EdgeSummary> = {}): EdgeSummary {
  return {
    edge_id: 'edge1',
    display_name: 'Edge One',
    status: 'online',
    location: 'dc-a',
    last_reported_at: '2026-01-01T00:00:00Z',
    threat_count: 0,
    risk_level: 'low',
    ...overrides,
  }
}

function makeThreat(overrides: Partial<Threat> = {}): Threat {
  return {
    id: 'threat-001',
    five_tuple: {
      src_ip: '10.0.0.5',
      src_port: 44000,
      dst_ip: '203.0.113.9',
      dst_port: 80,
      protocol: 'TCP',
    },
    classification: {
      primary_label: 'Exploit',
      secondary_label: 'Payload Delivery',
      confidence: 0.92,
      model: 'qwen',
    },
    flow_metadata: {
      start_time: '2026-01-01T00:00:00Z',
      end_time: '2026-01-01T00:00:05Z',
      packet_count: 10,
      byte_count: 2048,
      avg_packet_size: 204.8,
    },
    token_info: { token_count: 128, truncated: false },
    ...overrides,
  }
}

function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    incident_id: 'incident-abc12345',
    headline: 'Exploit activity toward 203.0.113.9:80',
    final_label: 'Exploit',
    risk_level: 'high',
    supporting_threat_count: 3,
    supporting_threat_ids: ['threat-001', 'threat-002', 'threat-003'],
    top_evidence_signals: ['malicious_payload_transfer'],
    primary_five_tuples: [],
    rationale: '3 related anomalous flows grouped.',
    ...overrides,
  }
}

function makeReport(
  threats: Threat[] = [],
  incidents: Incident[] = [],
): DetectionResult {
  return {
    meta: {
      task_id: 'task-1',
      timestamp: '2026-01-01T00:00:00Z',
      agent_version: '2.0.0',
      processing_time_ms: 1000,
    },
    statistics: {
      total_packets: 1000,
      total_flows: 100,
      normal_flows_dropped: 70,
      anomaly_flows_detected: threats.length,
      svm_filter_rate: '70.00%',
      bandwidth_reduction: '0.0%',
    },
    threats,
    incidents,
    metrics: {
      original_pcap_size_bytes: 50000,
      json_output_size_bytes: 5000,
      bandwidth_saved_percent: 90,
    },
  }
}

function makeLatestReport(
  edgeId: string,
  report: DetectionResult,
): EdgeLatestReport {
  return {
    edge_id: edgeId,
    report_id: `${edgeId}-report-1`,
    generated_at: '2026-01-01T00:00:00Z',
    summary: {
      headline: 'headline',
      risk_level: 'low',
      threat_count: report.threats.length,
      bandwidth_saved_percent: 90,
    },
    report,
  }
}

describe('buildNetworkPosture', () => {
  it('returns empty rows when there are no edges', () => {
    expect(buildNetworkPosture([], {})).toEqual([])
  })

  it('builds a row per edge even when no report is available', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const rows = buildNetworkPosture(edges, {})
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({
      edgeId: 'edge1',
      displayName: 'Edge One',
      threatCount: 0,
      incidentCount: 0,
      infectedHosts: [],
      primaryLabel: '待定',
      latestReport: null,
    })
  })

  it('aggregates threat count and dedupes infected hosts by src_ip', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const report = makeReport([
      makeThreat({
        five_tuple: { src_ip: '10.0.0.5', src_port: 1, dst_ip: 'a', dst_port: 1, protocol: 'TCP' },
      }),
      makeThreat({
        id: 'threat-002',
        five_tuple: { src_ip: '10.0.0.5', src_port: 2, dst_ip: 'b', dst_port: 2, protocol: 'TCP' },
      }),
      makeThreat({
        id: 'threat-003',
        five_tuple: { src_ip: '10.0.0.9', src_port: 3, dst_ip: 'c', dst_port: 3, protocol: 'TCP' },
      }),
    ])
    const reports = { edge1: makeLatestReport('edge1', report) }
    const rows = buildNetworkPosture(edges, reports)
    expect(rows[0].threatCount).toBe(3)
    expect(rows[0].infectedHosts).toEqual(['10.0.0.5', '10.0.0.9'])
  })

  it('derives primary label from first threat classification', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const report = makeReport([makeThreat()])
    const rows = buildNetworkPosture(edges, { edge1: makeLatestReport('edge1', report) })
    expect(rows[0].primaryLabel).toBe('Exploit')
  })

  it('falls back to incident final_label when no threats exist', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const report = makeReport([], [makeIncident({ final_label: 'C2' })])
    const rows = buildNetworkPosture(edges, { edge1: makeLatestReport('edge1', report) })
    expect(rows[0].primaryLabel).toBe('C2')
    expect(rows[0].incidentCount).toBe(1)
  })

  it('uses edge summary threat_count when report has no threats but summary does', () => {
    // Edge may have a summary threat_count but a report without threat detail.
    const edges = [makeEdge({ edge_id: 'edge1', threat_count: 5 })]
    const report = makeReport([], [])
    const reports = { edge1: makeLatestReport('edge1', report) }
    const rows = buildNetworkPosture(edges, reports)
    // No detailed threats -> count from summary fallback.
    expect(rows[0].threatCount).toBe(5)
  })

  it('ignores reports whose edge is not in the edge list', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const stale = makeLatestReport('edge9', makeReport([makeThreat()]))
    const rows = buildNetworkPosture(edges, { edge9: stale })
    expect(rows).toHaveLength(1)
    expect(rows[0].threatCount).toBe(0)
    expect(rows[0].latestReport).toBeNull()
  })

  it('skips empty src_ip when deduping infected hosts', () => {
    const edges = [makeEdge({ edge_id: 'edge1' })]
    const report = makeReport([
      makeThreat({
        five_tuple: { src_ip: '', src_port: 1, dst_ip: 'a', dst_port: 1, protocol: 'TCP' },
      }),
      makeThreat({
        id: 't2',
        five_tuple: { src_ip: '10.0.0.5', src_port: 2, dst_ip: 'b', dst_port: 2, protocol: 'TCP' },
      }),
    ])
    const rows = buildNetworkPosture(edges, { edge1: makeLatestReport('edge1', report) })
    expect(rows[0].infectedHosts).toEqual(['10.0.0.5'])
  })
})

describe('sumNetworkPosture', () => {
  function row(overrides: Partial<NetworkPostureRow> = {}): NetworkPostureRow {
    return {
      edgeId: 'edge1',
      displayName: 'Edge One',
      status: 'online',
      riskLevel: 'low',
      threatCount: 0,
      incidentCount: 0,
      primaryLabel: '待定',
      infectedHosts: [],
      latestReport: null,
      ...overrides,
    }
  }

  it('sums threats, incidents and unique infected hosts across edges', () => {
    const rows = [
      row({ edgeId: 'edge1', threatCount: 3, incidentCount: 1, infectedHosts: ['10.0.0.5', '10.0.0.9'] }),
      row({ edgeId: 'edge2', threatCount: 2, incidentCount: 0, infectedHosts: ['10.0.0.9', '10.0.0.2'] }),
    ]
    const summary = sumNetworkPosture(rows)
    expect(summary).toEqual({
      edgeCount: 2,
      alertedEdgeCount: 2,
      totalThreats: 5,
      totalIncidents: 1,
      totalInfectedHosts: 3,
    })
  })

  it('counts an offline edge as non-alerting', () => {
    const rows = [
      row({ edgeId: 'edge1', status: 'offline', threatCount: 0 }),
      row({ edgeId: 'edge2', status: 'online', threatCount: 1, infectedHosts: ['h'] }),
    ]
    const summary = sumNetworkPosture(rows)
    expect(summary.alertedEdgeCount).toBe(1)
    expect(summary.totalInfectedHosts).toBe(1)
  })
})
