# Agent Collaboration Demo Walkthrough

This walkthrough is the demo-day script for the upgraded console, edge-agent,
central-agent, review-agent, and action-agent loop. Follow the sections in
order, keep the Cockpit and Archive views visible, and call out the timeline
event names as they appear.

## 1. Preflight

1. Start the stack with the normal dev or compose profile.
2. Open the console and confirm the archive can load cases and corrections.
3. Check central-agent observability with `GET /api/v1/observability/summary` and `GET /metrics`.
4. Keep `CENTRAL_AGENT_REVIEW_RUNTIME=legacy` as the default runtime.
5. Keep `ENABLE_ADAPTERS=false` unless you are explicitly showing a trained adapter cutover.

## 2. APT Lateral Movement

Run the `apt-lateral` scenario from the scenario library. The expected story is
that multiple edges report partial local evidence, central-agent correlates the
shared identity and IOC signals, and one cross-edge case is created.

Narration checkpoints:

- `event_ingested`: edge-agent submits minimized structured intelligence.
- `case_created` or `case_updated`: central-agent attaches events into one case.
- `context_requested`: review-agent asks for evidence only where the case needs it.
- `context_attached`: edge-agent returns the requested evidence level.
- `case_reviewed`: review-agent resolves the campaign label.
- `action_dispatched`: action-agent sends a follow-up observation action.
- `action_acknowledged`: edge-agent confirms it accepted the action.
- `observation_adjusted`: edge-agent confirms the observation policy changed.

Cockpit checks:

- Timeline shows edge, central, review, and action roles.
- Evidence Ladder shows summary first, then evidence_plus or correlated_flows.
- Campaign view highlights at least two edges in the same case.
- The runtime label shows `legacy`.

## 3. Evidence Thin Loop

Run the `evidence-thin` scenario. The first event should be too thin for a
final decision, so review-agent must request context before resolution.

Expected event sequence:

- `event_ingested`
- `context_requested`
- `context_attached`
- `case_reviewed`
- `action_dispatched`

Operator checks:

- The case does not resolve before `context_requested`.
- The timeline explains which evidence level was requested.
- The action ledger records the observation action status.

## 4. False Positive Correction

Run the `false-positive` scenario. This shows the correction and training data
loop from P5.

Steps:

1. Select the generated case.
2. Put the case into the human review queue if it is not already marked `needs_human_review`.
3. Submit a final label such as `Benign`.
4. Add a concise reason and review note.
5. Confirm the timeline emits `correction_recorded`.
6. Confirm the corrections list includes the new row.

Training export:

```bash
rtk proxy python3 scripts/export_corrections_to_training.py \
  --db-path central-agent/data/central-agent.db \
  --output-dir model/train/edge_trafficllm_vllm/data/human_corrections
```

Retraining wrapper:

```bash
rtk proxy scripts/retrain-edge-adapter.sh \
  --model-path /root/anxun/model/train/qwen3.5-0.8b \
  --stage1-adapter /root/anxun/model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke
```

The resulting adapter stays under `artifacts/`. Keep `ENABLE_ADAPTERS=false`
for the default demo, then switch to `ENABLE_ADAPTERS=true` only when you are
ready to demonstrate serving an adapter with `DEFAULT_ADAPTER` and
`DEFAULT_ADAPTER_PATH`.

## 5. Runtime Comparison

Trigger review again with `runtime=langgraph` for the selected case. Compare
the node trace with `legacy` and point out that the business outcome should
remain stable while the decision path becomes more inspectable.

Checklist:

- `legacy` and `langgraph` both appear in review metadata.
- Decision trace contains node-level or timeline-level steps.
- No raw traffic is required in central-agent for the explanation.

## 6. Closing Signals

End the demo on the closed loop:

- Edge only uploads minimized evidence by default.
- Central correlates cross-edge evidence.
- Review asks for context when confidence is thin.
- Action dispatch changes edge observation behavior.
- Human correction creates `correction_recorded`.
- `export_corrections_to_training.py` produces training JSONL.
- `retrain-edge-adapter.sh` packages the next adapter training run.
