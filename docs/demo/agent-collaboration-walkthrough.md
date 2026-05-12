# 协同态势演练流程

This walkthrough is the operator-facing script for the console coordination
surface. Start on `协同态势`, keep the live topology, agent collaboration
timeline, and AI chat visible, then move into Workspace only when assigning demo
samples to individual edges.

## 1. Preflight

1. Start the stack with the normal dev or compose profile.
2. Open the console and confirm the default page is `协同态势`.
3. Check central-agent observability with `GET /api/v1/observability/summary` and `GET /metrics`.
4. Keep `ENABLE_ADAPTERS=false` unless you are explicitly showing a trained adapter cutover.
5. Confirm scenario and dry-run routes are absent; this flow uses 协同态势 plus real demo sample assignment.

## 2. 协同态势

Narrate the first screen as the operations view:

- Live topology shows online edge nodes and the central-agent node.
- Agent collaboration timeline separates edge lanes from central review activity.
- Status bar summarizes online edges, active tasks, and threat signals.
- AI chat is available through console `/api/chat` and central-agent `/api/v1/chat`.

Ask one network-scope question in the AI chat panel, then one edge-scope
question. If the external LLM is unavailable, call out the explicit degraded
response as expected operational behavior.

## 3. Per-Edge Sample Assignment

Move to Workspace and use `per-edge sample assignment`:

1. Select a demo sample from the sample library.
2. Use `将当前样本分配给全部 edge` for a synchronized run, or choose different samples per edge.
3. Start detection with `开始检测`.
4. Watch the active task rail and workflow progress update from real task status.

This replaces the old scenario manifest and dry-run flow. The demo now creates
real edge-agent detection tasks instead of in-memory scenario runs.

## 4. Collaboration Signals

Use the topology and timeline together:

- Edge lanes show local task progress and evidence flow.
- Central lane shows review activity and correlation summaries.
- Overview still exposes the P6 observability summary.
- Archive still provides case, report, and correction drill-down after detection.

## 5. Chat Handoff

The chat path is accepted when:

- frontend calls `sendChatMessage`;
- console backend handles `POST /api/chat`;
- central-agent handles `POST /api/v1/chat`;
- the response is visible in the coordination chat panel;
- degraded LLM mode returns a clear operator-facing message.

## 6. Closing Signals

End the demo on the new surface:

- `协同态势` is the first-viewport signal.
- Live topology and agent collaboration timeline show the system shape.
- AI chat lets an admin ask for network and edge-scope interpretation.
- Per-edge sample assignment supports multi-edge demo control.
- Scenario and dry-run code has been deleted from the current product path.
