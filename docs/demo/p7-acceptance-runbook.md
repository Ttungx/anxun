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

## 2. Scenario Coverage

The acceptance report must include dry-run pressure coverage for all Demo Day
stories:

- `apt-lateral`: cross-edge APT lateral movement.
- `evidence-thin`: thin evidence that must trigger context retrieval.
- `false-positive`: benign traffic that closes the human correction loop.

## 3. Timeline Chain

The cockpit narration must show the full collaboration chain:

- `context_requested`
- `context_attached`
- `case_reviewed`
- `action_dispatched`
- `action_acknowledged`
- `observation_adjusted`

Treat a missing event as a handoff blocker, not a presenter note.

## 4. Runtime Comparison

Use `legacy` as the baseline review runtime, then trigger the same case with
`langgraph`. The comparison should show the same business decision with a more
inspectable node or timeline trace.

## 5. Evidence Savings

The Evidence Ladder segment must describe raw pcap volume versus uploaded
structured evidence. The Demo Day target remains at least `80%` savings before
the raw-window tier is needed.

## 6. Human Correction Loop

The `false-positive` story must close the feedback loop:

1. Submit a human correction and confirm `correction_recorded`.
2. Export training samples with `export_corrections_to_training.py`.
3. Keep adapter serving disabled by default.
4. Use `retrain-edge-adapter.sh` only for the optional adapter training segment.

## 7. Handoff Decision

Use the JSON report as the handoff artifact:

- `status: "accepted"` means the demo can move to rehearsal or recording.
- `status: "blocked"` means at least one gate needs code, docs, or scenario
  contract repair before the handoff is credible.
