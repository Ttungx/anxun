// Shared collaboration vocabulary for the multi-agent pipeline.
//
// Mirror of `central-agent/app/collaboration.py`. The Python contract test
// `tests/test_collaboration_event_contract.py` keeps the two files in sync,
// so add new entry types in BOTH modules at the same time.

export const AGENT_ROLES = [
  'console',
  'edge',
  'central',
  'review',
  'action',
] as const

export type AgentRole = (typeof AGENT_ROLES)[number]

export const TIMELINE_ENTRY_TYPES = [
  // Live values already written by the central-agent today.
  'event_ingested',
  'context_requested',
  'context_received',
  'context_attached',
  'case_reviewed',
  'edge_action_dispatched',
  'tool_executed',
  // Reserved values for upcoming stages (P2+). Frontend consumers should
  // tolerate them silently rather than assert exhaustiveness on the live set.
  'action_acknowledged',
  'observation_adjusted',
  'correction_recorded',
] as const

export type TimelineEntryType = (typeof TIMELINE_ENTRY_TYPES)[number]

export const LIVE_TIMELINE_ENTRY_TYPES = new Set<TimelineEntryType>([
  'event_ingested',
  'context_requested',
  'context_received',
  'context_attached',
  'case_reviewed',
  'edge_action_dispatched',
  'tool_executed',
])

export const ACTION_TYPES = [
  'increase_observation',
  'track_entity',
  'extend_window',
  'raise_priority',
] as const

export type ActionType = (typeof ACTION_TYPES)[number]

export const LIVE_ACTION_TYPES = new Set<ActionType>([
  'increase_observation',
  'track_entity',
])

export const REVIEW_DECISIONS = [
  'confirm',
  'correct',
  'request_more_context',
] as const

export type ReviewDecision = (typeof REVIEW_DECISIONS)[number]

export const LIVE_REVIEW_DECISIONS = new Set<ReviewDecision>([
  'confirm',
  'correct',
  'request_more_context',
])

// Convenience guards that frontend components can use without importing the
// constants directly. Returns `null` for unknown values so callers can decide
// how to render unfamiliar future entry types instead of crashing.

export function asTimelineEntryType(
  value: unknown,
): TimelineEntryType | null {
  if (typeof value !== 'string') return null
  return (TIMELINE_ENTRY_TYPES as readonly string[]).includes(value)
    ? (value as TimelineEntryType)
    : null
}

export function asActionType(value: unknown): ActionType | null {
  if (typeof value !== 'string') return null
  return (ACTION_TYPES as readonly string[]).includes(value)
    ? (value as ActionType)
    : null
}

export function asReviewDecision(value: unknown): ReviewDecision | null {
  if (typeof value !== 'string') return null
  return (REVIEW_DECISIONS as readonly string[]).includes(value)
    ? (value as ReviewDecision)
    : null
}

export function asAgentRole(value: unknown): AgentRole | null {
  if (typeof value !== 'string') return null
  return (AGENT_ROLES as readonly string[]).includes(value)
    ? (value as AgentRole)
    : null
}
