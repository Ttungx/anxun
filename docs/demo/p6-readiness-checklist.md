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

## 2. Coordination Surface

Run the P6 readiness checker. The `--scenario-iterations` flag is kept for CLI
compatibility, but scenario and dry-run code has been intentionally deleted for
the coordination surface overhaul:

```bash
rtk proxy python3 scripts/p6_readiness_check.py --scenario-iterations 5
```

The report must mark `coordination surface` as passing. The expected demo
surface includes `协同态势`, live topology, AI chat through `/api/chat` and
`/api/v1/chat`, per-edge sample assignment, and confirmed removal of the old
scenario/dry-run path.

## 3. Observability

Confirm the central and console observability surfaces are reachable and match
the deployment/API reference docs:

- Central summary: `GET /api/v1/observability/summary`
- Console proxy summary: `GET /api/observability/summary`
- Prometheus metrics: `GET /metrics`

The overview dashboard should still show the P6 observability summary without
hiding the existing case workflow.

## 4. Demo Walkthrough

Use `docs/superpowers/plans/2026-05-12-competition-demo-overhaul.md` as the
narration contract. It must cover the first-screen `协同态势`, live
topology, agent collaboration timeline, AI chat, and per-edge sample assignment.

## 5. Chat Degraded Mode

The admin chat should call the console proxy `/api/chat`, which forwards to
central-agent `/api/v1/chat`. If the external LLM is unavailable, treat the
visible degraded response as demo-ready only when it is explicit and actionable.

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
