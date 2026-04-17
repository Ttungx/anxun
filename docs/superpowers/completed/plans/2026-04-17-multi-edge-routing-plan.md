# Multi-Edge Routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make uploads target one selected edge by default and allow multi-edge fan-out only through an explicit broadcast mode.

**Architecture:** Keep routing logic in a backend helper, then expose a matching request shape and explicit controls in the frontend so runtime behavior and UI semantics stay aligned.

**Tech Stack:** Python, FastAPI, React, TypeScript, pytest, Vitest

---

## File Structure

- Create: `console/backend/app/edge_routing.py`
  - Owns target resolution and explicit broadcast rules.
- Modify: `console/backend/app/main.py`
  - Uses the routing helper instead of a single fixed edge URL.
- Modify: `console/backend/tests/test_demo_samples.py`
  - Verifies single-edge default behavior.
- Modify: `console/frontend/src/api/client.ts`
  - Sends `edge_id` and broadcast fields.
- Modify: `console/frontend/src/types/api.ts`
  - Defines request and result types for targeted/broadcast detection.
- Modify: `console/frontend/src/App.tsx`
  - Adds edge selector and broadcast controls.
- Modify: `console/frontend/src/lib/view-models.test.ts`
  - Locks in request payload semantics.

---

### Task 1: Implement Backend Target Resolution

**Files:**
- Create: `console/backend/app/edge_routing.py`
- Modify: `console/backend/tests/test_demo_samples.py`
- Modify: `console/backend/app/main.py`

- [ ] **Step 1: Write the failing backend routing tests**

```python
from app.edge_routing import resolve_edge_targets


def test_resolve_edge_targets_defaults_to_single_selected_edge():
    targets = resolve_edge_targets(
        selected_edge_id="edge2",
        broadcast_edge_ids=[],
        edge_url_map={"edge1": "http://edge-agent:8002", "edge2": "http://edge-agent-edge2:8002"},
    )

    assert targets == [("edge2", "http://edge-agent-edge2:8002")]
```

- [ ] **Step 2: Run the backend tests and confirm they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q console/backend/tests/test_demo_samples.py -k edge_targets`

Expected: FAIL because the routing helper does not exist yet.

- [ ] **Step 3: Implement the routing helper**

```python
def resolve_edge_targets(
    *,
    selected_edge_id: str,
    broadcast_edge_ids: list[str],
    edge_url_map: dict[str, str],
    broadcast_enabled: bool = False,
) -> list[tuple[str, str]]:
    if broadcast_enabled and broadcast_edge_ids:
        return [(edge_id, edge_url_map[edge_id]) for edge_id in broadcast_edge_ids if edge_id in edge_url_map]
    if selected_edge_id not in edge_url_map:
        raise ValueError(f"Unknown edge_id: {selected_edge_id}")
    return [(selected_edge_id, edge_url_map[selected_edge_id])]
```

- [ ] **Step 4: Wire the helper into the demo upload path**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q console/backend/tests/test_demo_samples.py -k edge_targets`

Expected: PASS

### Task 2: Expose Matching Frontend Controls

**Files:**
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/lib/view-models.test.ts`

- [ ] **Step 1: Send the targeted upload request shape from the client**

```ts
export async function detectDemoSample(sampleId: string, edgeId: string, broadcastEdgeIds: string[] = []) {
  const response = await fetch(`${API_BASE}/detect-demo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      sample_id: sampleId,
      edge_id: edgeId,
      broadcast_edge_ids: broadcastEdgeIds,
      broadcast_enabled: broadcastEdgeIds.length > 0,
    }),
  })
  return response.json()
}
```

- [ ] **Step 2: Add UI controls for edge selection and explicit broadcast**

Expected UI behavior:
- one selected edge by default
- explicit toggle or comparable affordance for broadcast mode
- no silent fan-out to all edges

- [ ] **Step 3: Verify frontend payload expectations**

Run: `rtk /root/anxun/.venv/bin/python -m vitest run console/frontend/src/lib/view-models.test.ts`

Expected: PASS

### Task 3: Verify the Workstream End-to-End

**Files:**
- Modify: `console/backend/app/main.py`
- Modify: `console/frontend/src/App.tsx`

- [ ] **Step 1: Verify a normal request targets one edge**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge2","broadcast_enabled":false,"broadcast_edge_ids":[]}'
```

Expected:
- one task only
- task is associated with `edge2`

- [ ] **Step 2: Verify broadcast stays explicit**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge1","broadcast_enabled":true,"broadcast_edge_ids":["edge1","edge2","edge3"]}'
```

Expected:
- multiple targeted edge ids are returned
- this only happens when broadcast is explicitly enabled

### Task 4: Commit the Workstream

**Files:**
- Create: `console/backend/app/edge_routing.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/tests/test_demo_samples.py`
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/lib/view-models.test.ts`

- [ ] **Step 1: Commit the routing work**

```bash
rtk git add console/backend/app/edge_routing.py console/backend/app/main.py console/backend/tests/test_demo_samples.py console/frontend/src/api/client.ts console/frontend/src/types/api.ts console/frontend/src/App.tsx console/frontend/src/lib/view-models.test.ts
rtk git commit -m "feat: target demo uploads to selected edge by default"
```

Expected: one focused commit with only Workstream C files.
