# Demo Classification Credibility Master Implementation Plan

> **Status Update (2026-04-18):** Workstream A, B, C are COMPLETED and archived. Workstream D is IN_PROGRESS.
>
> Completed child plans have been moved to `docs/superpowers/completed/plans/`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Coordinate the demo-credibility project as four parallel workstreams with one master control path, so multiple agents can work concurrently without conflicting boundaries.

**Architecture:** Keep this file intentionally thin and orchestration-focused. Detailed implementation lives in four child plans; this master plan only defines dispatch order, merge checkpoints, and global verification.

**Tech Stack:** FastAPI, Pydantic, React, TypeScript, Markdown, pytest, unittest, Vitest, Docker Compose

---

## File Structure

### Master Control

- Modify: `docs/superpowers/plans/2026-04-16-demo-classification-credibility-plan.md`
  - Owns orchestration, sequencing, and merge checkpoints.
- Modify: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md`
  - Owns the top-level dependency graph and workstream boundaries.

### Parallel Child Plans

- Create: `docs/superpowers/plans/2026-04-17-edge-classification-contract-plan.md`
  - Agent-facing plan for structured LLM classification contract work.
- Create: `docs/superpowers/plans/2026-04-17-edge-guardrail-aggregation-plan.md`
  - Agent-facing plan for guardrails, incidents, and edge report payload shaping.
- Create: `docs/superpowers/plans/2026-04-17-multi-edge-routing-plan.md`
  - Agent-facing plan for single-edge default uploads and explicit broadcast mode.
- Create: `docs/superpowers/plans/2026-04-17-central-console-demo-presentation-plan.md`
  - Agent-facing plan for central compatibility, incident-first console rendering, and competition docs.

---

### Task 1: Dispatch Parallel Workstreams

**Files:**
- Read: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md`
- Read: `docs/superpowers/plans/2026-04-17-edge-classification-contract-plan.md`
- Read: `docs/superpowers/plans/2026-04-17-multi-edge-routing-plan.md`

- [ ] **Step 1: Launch Workstream A on a dedicated agent**

Use: `docs/superpowers/plans/2026-04-17-edge-classification-contract-plan.md`

Expected:
- Agent A owns only edge classification contract files
- Agent A does not modify central/console presentation code

- [ ] **Step 2: Launch Workstream C on a dedicated agent in parallel**

Use: `docs/superpowers/plans/2026-04-17-multi-edge-routing-plan.md`

Expected:
- Agent B owns only routing and upload semantics files
- Agent B does not change edge classification logic

- [ ] **Step 3: Keep a shared merge note with the two public interfaces**

Track:
- stable classification fields from Workstream A
- stable request/response shape from Workstream C

Expected:
- the next two workstreams can consume these interfaces without re-reading unrelated code

### Task 2: Launch Dependent Workstreams After Interface Freeze

**Files:**
- Read: `docs/superpowers/plans/2026-04-17-edge-guardrail-aggregation-plan.md`
- Read: `docs/superpowers/plans/2026-04-17-central-console-demo-presentation-plan.md`

- [ ] **Step 1: Start Workstream B once Workstream A field names are stable**

Dependency gate:
- `llm_raw_label`
- `llm_confidence`
- `final_label`
- `final_reason`

Expected:
- Agent C can implement guardrails and incidents without redefining the contract

- [ ] **Step 2: Start Workstream D once Workstream B and C outward contracts are stable**

Dependency gate:
- `incidents` exists in the result/report structure
- upload requests use explicit `edge_id` plus broadcast controls

Expected:
- Agent D can finish central/console consumption and human-facing docs without revisiting routing or edge internals

### Task 3: Merge at Two Explicit Checkpoints

**Files:**
- Modify: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md` only if workstream boundaries change

- [ ] **Step 1: Run checkpoint one after Workstream A and C land**

Review questions:
- Is the classification contract stable enough for downstream users?
- Is upload routing now clearly single-edge by default?

Expected:
- downstream work starts from stable contracts instead of assumptions

- [ ] **Step 2: Run checkpoint two after Workstream B and D land**

Review questions:
- Do `central-agent` and `console` consume the same incident-aware result shape?
- Are competition docs consistent with the real runtime semantics?

Expected:
- no unresolved field-name drift remains across agents

### Task 4: Run Final Demo Verification

**Files:**
- Read: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md`

- [ ] **Step 1: Rebuild or restart the touched services**

Run:
- `rtk docker compose --profile multi-edge ps`
- `rtk docker compose --profile multi-edge up -d --force-recreate --no-build console edge-agent edge-agent-edge2 edge-agent-edge3 central-agent llm-service svm-filter-service`

Expected:
- all required demo services return to healthy status

- [ ] **Step 2: Verify default single-edge routing**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge2","broadcast_enabled":false,"broadcast_edge_ids":[]}'
```

Expected:
- response is bound to `edge2`
- no implicit fan-out happens

- [ ] **Step 3: Verify incident-first credibility**

Run:
- `rtk proxy curl -s http://localhost:3000/api/edges`
- `rtk proxy curl -s http://localhost:8003/api/v1/edges/edge1/reports/latest`

Expected:
- latest headline is not `Normal`
- response includes `incidents`
- central and console agree on the main risk story

- [ ] **Step 4: Verify the human-facing competition docs exist**

Run:
- `rtk find docs/比赛文档 -maxdepth 1 -type f | sort`
- `rtk rg -n "^---$|^name:|^description:|^type:|^status:" docs/比赛文档`

Expected:
- human-facing docs exist under `docs/比赛文档`
- those docs do not contain `docs/superpowers` metadata frontmatter

### Task 5: Close the Loop and Record the Final State

**Files:**
- Modify: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md` only if dependency or acceptance language changed during execution
- Modify: `docs/superpowers/plans/2026-04-16-demo-classification-credibility-plan.md` only if orchestration guidance needs factual updates after implementation

- [ ] **Step 1: Record any interface drift immediately**

Only update master docs if one of these changed:
- workstream boundaries
- dependency order
- global acceptance criteria

Expected:
- master docs remain a trustworthy dispatch entrypoint

- [ ] **Step 2: Commit only the orchestration-doc changes if needed**

```bash
rtk git add docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md docs/superpowers/plans/2026-04-16-demo-classification-credibility-plan.md
rtk git commit -m "docs: split demo credibility work into parallel workstreams"
```

Only do this commit if the master docs changed after execution review. If no factual update is needed, skip the commit.

---

## Child Plan Index

### Completed (archived to completed/plans/)

- Workstream A: `docs/superpowers/completed/plans/2026-04-17-edge-classification-contract-plan.md` - COMPLETED
- Workstream B: `docs/superpowers/completed/plans/2026-04-17-edge-guardrail-aggregation-plan.md` - COMPLETED
- Workstream C: `docs/superpowers/completed/plans/2026-04-17-multi-edge-routing-plan.md` - COMPLETED

### Active

- Workstream D: `docs/superpowers/plans/2026-04-17-central-console-demo-presentation-plan.md` - IN_PROGRESS

## Self-Review

### Spec Coverage

- Structured classification contract: delegated to child Workstream A
- Guardrails plus incidents: delegated to child Workstream B
- Multi-edge upload semantics: delegated to child Workstream C
- Central/console rendering plus competition docs: delegated to child Workstream D
- Final integration and verification: retained in the master plan

### Placeholder Scan

- No child workstream is referred to only by nickname; each has an exact file path
- Merge checkpoints and verification commands are explicit

### Type Consistency

- Workstream dependencies reference one stable result contract vocabulary
- Master orchestration uses one stable routing vocabulary: `edge_id`, `broadcast_enabled`, `broadcast_edge_ids`
