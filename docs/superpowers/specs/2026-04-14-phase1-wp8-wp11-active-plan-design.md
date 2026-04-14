# Phase 1 WP-8 to WP-11 Active Plan Design

## Context

Tanwei's original Edge/Central collaboration Phase 1 plan was archived on 2026-04-13 with WP-1 through WP-7 marked complete. The repository currently has no active milestone, but the team has decided to continue Phase 1 with a focused follow-on batch of work packages: WP-8 through WP-11.

The design goal is to represent that continuation in `docs/exec-plans/active-plan.md` without rewriting history or weakening the meaning of the archived plan.

## Decision Summary

- Keep `docs/exec-plans/completed/2026-04-edge-central-collab-phase1.md` unchanged as the historical record for WP-1 through WP-7.
- Reuse `docs/exec-plans/active-plan.md` as the single source of truth for current execution.
- Treat WP-8 through WP-11 as the current active continuation of Phase 1.
- Do not restate all historical work packages in the active plan; summarize WP-1 through WP-7 as completed background and link to the archive.

## Why This Structure

This keeps the historical archive trustworthy while making the current execution entry point easy to scan. It also matches the repository's existing convention that `active-plan.md` should describe active work rather than serve as a full project history ledger.

## Target Shape of `active-plan.md`

### 1. Title and Status

The file should be reframed as the current active plan for Phase 1, not a blank placeholder. It should explicitly state that:

- WP-1 through WP-7 were completed on 2026-04-13
- Phase 1 follow-on work is now reopened with WP-8 through WP-11 as the active set
- The archive remains the source for the already completed portion

### 2. Goal Statement

The active plan should describe this round's goal in one sentence:

Move the system from single-edge collaboration closure to multi-edge deployable, verifiable, correlatable, and operable Phase 1 readiness.

### 3. Work Package Section

The plan should list only WP-8 through WP-11. Each work package should use a consistent structure:

- goal
- scope
- deliverables
- acceptance criteria
- initial status

All four work packages should start in `planned` state.

## Work Package Definitions

### WP-8 Multi-Edge Topology and Deployment Closure

Goal:
Enable 2 to 3 edge-agent instances to run in parallel with distinct identities and controlled deployment wiring.

Scope:
- multi-edge compose or deployment topology
- per-edge `edge_id` separation
- central-agent ingestion compatibility
- resource and configuration guardrails

Deliverables:
- updated deployment plan for multiple edge agents
- explicit configuration pattern for multiple `edge_id` values
- documented multi-edge startup and routing rules

Acceptance criteria:
- at least two edge agents can run concurrently
- central-agent can distinguish their upstream events
- console and central views can attribute reports and cases to the correct edge

Initial status:
`planned`

### WP-9 Multi-Edge Integration Validation and Governance

Goal:
Close the current validation gap by making multi-edge reporting and review flows repeatable and auditable.

Scope:
- multi-edge event reporting checks
- case creation and review checks
- manual network analysis validation
- governance checks for cloud-bound structured data only

Deliverables:
- repeatable validation path for multi-edge end-to-end behavior
- governance checks covering forbidden raw evidence fields
- criteria for closing TD-012

Acceptance criteria:
- a repeatable validation workflow exists for multi-edge ingest and review
- manual network analysis can be exercised against multi-edge data
- forbidden raw pcap or payload data remains outside the cloud contract

Initial status:
`planned`

### WP-10 Central Cross-Edge Correlation Enhancement

Goal:
Strengthen the central-agent's role as the cross-edge cognition plane by improving cross-edge correlation outputs.

Scope:
- case detail correlation summary improvements
- same-entity, same-IOC, or same-time-window cross-edge grouping signals
- clearer review and investigation semantics in central outputs

Deliverables:
- improved cross-edge correlation representation in case details
- clearer central review outputs for multi-edge cases
- documented correlation expectations for operators

Acceptance criteria:
- at least one class of cross-edge correlation can be queried and reviewed end to end
- case detail makes correlation provenance understandable to operators

Initial status:
`planned`

### WP-11 Console Multi-Edge Control Plane Enhancement

Goal:
Upgrade the console from basic visibility to practical multi-edge control-plane usability.

Scope:
- edge-aware browsing and filtering
- cross-edge case navigation
- consolidated manual network analysis entry points
- resilient list and detail behavior under partial failures

Deliverables:
- console behavior for multi-edge browsing and filtering
- clearer operator path for edge-scoped and network-scoped actions
- preserved usability when detail panels fail or reload

Acceptance criteria:
- an operator can browse multiple edges from one console entry point
- an operator can view cases and trigger network analysis without losing multi-edge context
- list visibility remains stable during detail loading or error states

Initial status:
`planned`

## Out of Scope for This Active Plan

The active plan must explicitly keep the following items out of scope:

- training, fine-tuning, or retraining pipelines
- automated model release, rollback, or gray rollout systems
- automatic network-wide analysis triggering
- default raw pcap or payload upload to central-agent

## Red Lines to Preserve

The plan must restate the core constraints already established in the architecture docs:

- console remains the single control-plane entry point
- each edge must remain independently usable
- raw pcap, raw payload, and full packet hex stay off the cloud path by default
- network-wide analysis remains manual
- multi-edge expansion must not break the lightweight deployment assumptions

## Completion / Exit Criteria

This continuation can be archived once:

- WP-8 through WP-11 are completed
- multi-edge deployment and validation are documented
- central correlation behavior is demonstrable
- console multi-edge control-plane behavior is in place
- `active-plan.md` can return to a no-active-milestone state or move forward to the next milestone

## Planned Follow-Through

After this spec is approved, the next step is to update `docs/exec-plans/active-plan.md` so it becomes the active execution entry for WP-8 through WP-11 only, while preserving the existing Phase 1 archive untouched.
