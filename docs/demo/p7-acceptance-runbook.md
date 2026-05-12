# P7 Acceptance Runbook

P7 is the final production handoff and demo acceptance gate. It does not add a
new runtime feature; it proves the P6 collaboration system is ready to rehearse,
present, and re-check from a clean repository state.

## 1. Commands

Run the P7 acceptance checker first:

```bash
rtk proxy python3 scripts/p7_acceptance_check.py --scenario-iterations 5
```

Then run the full regression:

```bash
rtk proxy ./scripts/test.sh
```

The handoff is accepted only when `p7_acceptance_check.py` returns
`status: "accepted"` and `./scripts/test.sh` passes in the same window.

## 2. Demo Surface Coverage

The acceptance report must cover the coordination surface:

- `协同态势` is the first screen.
- Live topology and agent collaboration timeline are visible.
- AI chat reaches `/api/chat` and central-agent `/api/v1/chat`.
- Per-edge sample assignment replaces the old scenario runner.
- Scenario/dry-run code is deleted.

## 3. Theater Storyboard

The cockpit narration must show the operations story in one screen:

- Live topology reflects online edge nodes and central-agent.
- Agent collaboration timeline shows edge and central lanes.
- AI chat can answer network or edge-scope questions.
- Workspace can assign different demo samples per edge before starting detection.

Treat a missing panel as a handoff blocker, not a presenter note.

## 4. Chat Handoff

The chat path is accepted when the console posts to `/api/chat`, central-agent
serves `/api/v1/chat`, and LLM degraded mode is visible if provider credentials
or network access are unavailable.

## 5. Scenario Replacement

Scenario and dry-run code has been deleted. Do not rehearse from the old
scenario manifest library; rehearse from 协同态势 plus per-edge sample
assignment.

## 6. Operational Notes

1. Keep adapters disabled by default unless an adapter artifact is explicitly selected.
2. Confirm `/api/observability/summary` and `/metrics` are still documented and reachable.
3. Keep the old scenario/dry-run route absent from the console backend.

## 7. Handoff Decision

Use the JSON report as the handoff artifact:

- `status: "accepted"` means the demo can move to rehearsal or recording.
- `status: "blocked"` means at least one gate needs code, docs, or scenario
  contract repair before the handoff is credible.
