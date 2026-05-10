export interface TaskStatus {
  task_id: string
  status: string
  stage: PipelineStage
  progress: number
  overall_progress?: number
  stage_progress?: number
  stage_counters?: Record<string, number>
  message: string
  last_progress_at?: string | null
  updated_at?: string | null
  recoverable?: boolean
  replay_cursor?: Record<string, number>
  active_window_count?: number
  queue_depth?: number
  recent_stage_events?: Array<Record<string, unknown>>
}

export interface ActiveTaskSummary {
  task_id: string
  status: string
  stage: PipelineStage
  overall_progress: number
  stage_progress?: number
  filename: string
  last_progress_at?: string | null
  updated_at?: string | null
  recoverable: boolean
}

export interface CentralReportingMeta {
  status: string
  central_url?: string
  central_report_id?: string
  error?: string
}

export type PipelineStage =
  | 'pending'
  | 'packet_intake'
  | 'flow_sketch'
  | 'svm_prefilter'
  | 'windowed_reassembly'
  | 'deep_analysis'
  | 'archive_report'
  | 'completed'
  | 'failed'

export interface Threat {
  id: string
  five_tuple: {
    src_ip: string
    src_port: number
    dst_ip: string
    dst_port: number
    protocol: string
  }
  classification: {
    primary_label: string
    secondary_label: string
    confidence: number
    model: string
  }
  flow_metadata: {
    start_time: string
    end_time: string
    packet_count: number
    byte_count: number
    avg_packet_size: number
  }
  token_info: {
    token_count: number
    truncated: boolean
  }
}

export interface Incident {
  incident_id: string
  headline: string
  final_label: string
  risk_level: string
  supporting_threat_count: number
  supporting_threat_ids: string[]
  top_evidence_signals: string[]
  primary_five_tuples: Array<{
    src_ip?: string
    src_port?: number
    dst_ip?: string
    dst_port?: number
    protocol?: string
    [key: string]: unknown
  }>
  rationale: string
}

export interface DetectionResult {
  meta: {
    task_id: string
    timestamp: string
    agent_version: string
    processing_time_ms: number
    central_reporting?: CentralReportingMeta | null
  }
  statistics: {
    total_packets: number
    total_flows: number
    normal_flows_dropped: number
    anomaly_flows_detected: number
    svm_filter_rate: string
    bandwidth_reduction: string
  }
  threats: Threat[]
  incidents?: Incident[]
  metrics: {
    original_pcap_size_bytes: number
    json_output_size_bytes: number
    bandwidth_saved_percent: number
  }
}

export interface DetectionResponse {
  status: string
  task_id: string
  message: string
}

export type SampleSource = 'upload' | 'demo'

export interface DemoSample {
  id: string
  filename: string
  display_name: string
  size_bytes: number
}

export interface ScenarioSummary {
  scenario_id: string
  title: string
  summary: string
  target_edges: string[]
  step_count: number
  tags: string[]
  expected_review_decision?: string | null
  expected_action_types: string[]
  requires_context_request: boolean
}

export interface ScenarioStepDetail {
  step_id: string
  edge_id: string
  sample: string
  pcap_path?: string | null
  expected_label: string
  expected_agent_effect: string
  delay_seconds: number
  notes?: string | null
}

export interface ScenarioExpectations {
  min_case_count: number
  min_cross_edge_signal_count: number
  expected_review_decision?: string | null
  expected_action_types: string[]
  requires_context_request: boolean
  notes?: string | null
}

export interface ScenarioDetail extends ScenarioSummary {
  schema_version: string
  goals: string[]
  steps: ScenarioStepDetail[]
  expectations: ScenarioExpectations
}

export interface ScenarioExpectationReportItem {
  check_id: string
  label: string
  expected: string | number | boolean | string[] | null
  status: string
  note: string
}

export interface ScenarioRunStep {
  step_id: string
  edge_id: string
  sample: string
  expected_label: string
  expected_agent_effect: string
  delay_seconds: number
  status: string
  dry_run_note: string
}

export interface ScenarioRun {
  run_id: string
  scenario_id: string
  status: string
  created_at: string
  updated_at: string
  scenario_title: string
  summary: string
  target_edges: string[]
  steps: ScenarioRunStep[]
  expectation_report: ScenarioExpectationReportItem[]
}

export interface EdgeSummary {
  edge_id: string
  display_name: string
  status: string
  location: string
  last_reported_at: string
  threat_count: number
  risk_level: string
}

export interface EdgeReportSummary {
  headline: string
  risk_level: string
  threat_count: number
  bandwidth_saved_percent: number
}

export interface EdgeLatestReport {
  edge_id: string
  report_id: string
  generated_at: string
  summary: EdgeReportSummary
  report: DetectionResult
}

export type EdgeReportHistoryItem = EdgeLatestReport

export interface NetworkAnalysisSummary {
  edge_count: number
  edges_with_alerts: number
  total_threats: number
  highest_risk_edge: string
  recommended_action: string
}

export interface NetworkAnalysisEdge {
  edge_id: string
  display_name: string
  threat_count: number
  risk_level: string
  generated_at: string
}

export interface NetworkAnalysisResult {
  analysis_id: string
  generated_at: string
  summary: NetworkAnalysisSummary
  edges: NetworkAnalysisEdge[]
}

export interface ObservabilitySummary {
  generated_at: string
  case_count_by_status: Record<string, number>
  timeline_event_count_by_agent_role: Record<string, number>
  timeline_event_count_by_type: Record<string, number>
  timeline_event_count_by_role_and_type: Record<string, Record<string, number>>
  action_count_by_status: Record<string, number>
  action_failure_rate: number
  review_decision_latency_ms_avg: number | null
}

export interface CorrelationSignal {
  signal_type: string
  signal_key: string
  signal_value: string
  edge_ids: string[]
  event_ids: string[]
  source_paths: string[]
}

export interface CorrelationSummary {
  case_id: string
  event_count: number
  edge_count: number
  edge_ids: string[]
  label_counts: Record<string, number>
  cross_edge_signal_count: number
  cross_edge_signals: CorrelationSignal[]
  time_window: {
    first_reported_at: string | null
    last_reported_at: string | null
    window_seconds: number
  }
}

export interface DemoDetectRequest {
  sample_id: string
  edge_id: string
  broadcast_enabled: boolean
  broadcast_edge_ids: string[]
}

export interface NetworkAnalyzeRequest {
  edge_ids?: string[]
}

export interface CaseReviewDecision {
  decision?: string | null
  final_label?: string | null
  final_confidence?: number | null
  reason?: string | null
  context?: Record<string, unknown> | null
  review_scope?: string
  signal_count?: number
  correlated_edge_ids?: string[]
  top_signals?: Array<{
    signal_type: string
    signal_value: string
    edge_ids: string[]
  }>
}

export interface CaseTimelineEntry {
  entry_id?: string
  case_id?: string
  entry_type: string
  payload: Record<string, unknown>
  created_at: string
  agent_role?: string | null
  runtime?: string | null
}

export interface CaseActionRecord {
  action_id: string
  case_id: string
  event_id?: string | null
  edge_id?: string | null
  action_type: string
  status: string
  payload: Record<string, unknown>
  response?: Record<string, unknown> | null
  dispatched_at?: string | null
  acknowledged_at?: string | null
  applied_at?: string | null
  runtime?: string | null
}

export interface CaseSummary {
  case_id: string
  primary_event_id: string
  status: string
  priority: string
  edge_ids: string[]
  opened_at: string
  updated_at: string
  final_label: string | null
  final_confidence: number | null
  resolution_reason: string | null
}

export interface CaseDetail extends CaseSummary {
  correlation_summary: CorrelationSummary
  events: Array<Record<string, unknown>>
  timeline: CaseTimelineEntry[]
  actions?: CaseActionRecord[]
  runtime?: string | null
  decision_trace?: Array<Record<string, unknown>>
  review: CaseReviewDecision
}

export interface CorrectionRecord {
  record_id: string
  case_id: string
  event_id: string
  edge_id: string
  flow_id: string
  edge_label: string
  edge_confidence: number | null
  central_label: string
  central_confidence: number | null
  correction_reason: string
  review_notes?: string | null
  initial_evidence_summary: Record<string, unknown>
  retrieved_context_summary: Record<string, unknown>
  model_versions: Record<string, unknown>
  review_status: string
  created_at: string
}

export interface CaseReviewResult {
  case_id: string
  decision: string
  final_label: string | null
  final_confidence: number | null
  reason: string | null
  context: Record<string, unknown>
}

export interface HumanReviewRequest {
  reason: string
}

export interface HumanReviewSubmission {
  final_label: string
  reason: string
  notes?: string
}

export interface HumanReviewResult {
  status: string
  case: CaseSummary
  correction?: CorrectionRecord | null
}
