# P6 Readiness Checklist

This checklist is the release gate for the P6 performance, stability, and
defense-demo polish phase. Run it after feature work and before recording or
presenting the end-to-end collaboration demo.

## 1. Regression Gate

Run the full project regression:

```bash
rtk proxy ./scripts/test.sh
```

The script must complete successfully. It covers backend pytest, frontend
Vitest, and the production frontend build command:

```bash
npm --prefix console/frontend run build
```

## 2. Scenario Dry-Run Pressure

Run the P6 readiness checker with enough scenario iterations to exercise the
scenario runner store repeatedly:

```bash
rtk proxy python3 scripts/p6_readiness_check.py --scenario-iterations 5
```

The report must mark `scenario dry-run pressure` as passing. The expected demo
scenario set includes `apt-lateral`, `evidence-thin`, and `false-positive`.

## 3. Observability

Confirm the central and console observability surfaces are reachable and match
the deployment/API reference docs:

- Central summary: `GET /api/v1/observability/summary`
- Console proxy summary: `GET /api/observability/summary`
- Prometheus metrics: `GET /metrics`

The overview dashboard should show the P6 observability summary without hiding
the existing case workflow.

## 4. Demo Walkthrough

Use `docs/demo/agent-collaboration-walkthrough.md` as the narration script. It
must cover the full loop: multi-edge detection, cross-edge correlation,
`context_requested`, `context_attached`, review, action dispatch, edge
observation adjustment, human correction, correction export, and retraining.

## 5. Runtime Comparison

Keep `legacy` as the default review runtime for the baseline path, then trigger
the same case with `langgraph` for the comparison segment. The business outcome
should stay stable while the node/timeline trace becomes more inspectable.

## 6. Adapter Toggle

Keep adapters disabled for the default demo:

```bash
ENABLE_ADAPTERS=false
```

Only opt in for the adapter cutover segment after a retraining artifact exists:

```bash
ENABLE_ADAPTERS=true
DEFAULT_ADAPTER_PATH=/root/anxun/artifacts/<adapter-name>
```

Do not present adapter serving as enabled unless the service has been started
with the explicit toggle and path.

## 7. Completion Signal

P6 is ready only when `p6_readiness_check.py` returns `status: "ready"` and
`./scripts/test.sh` passes in the same handoff window.

## 8. P7 Handoff Gate

After P6 is ready, run the final P7 acceptance gate:

```bash
rtk proxy python3 scripts/p7_acceptance_check.py --scenario-iterations 5
```

Use `docs/demo/p7-acceptance-runbook.md` as the final production handoff and
demo acceptance procedure.
