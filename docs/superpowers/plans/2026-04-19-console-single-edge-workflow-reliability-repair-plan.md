# Console Single-Edge Workflow Reliability Repair Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restore a truthful, testable single-edge detection workflow by removing fake-success fallbacks, restricting routing to real edges, exposing accurate failure states, and normalizing classification labels.

**Architecture:** Keep the existing service contracts, but tighten runtime truth boundaries. `console/backend` becomes the authority for what edges are currently routable, `console/frontend` consumes only those routable edges for task creation, and `edge-agent` normalizes model labels into a canonical contract before downstream use.

**Tech Stack:** FastAPI, React 18, TypeScript, Vitest, Testing Library, Python unittest/pytest-compatible suites, CSS Modules

---

## File Map

- `console/backend/app/main.py`
  - Edge URL map construction, task lifecycle, edge failure handling, `/api/edges`.
- `console/backend/app/edge_routing.py`
  - Detection target resolution.
- `console/backend/tests/test_demo_samples.py`
  - Demo task routing and detection pipeline tests.
- `console/backend/tests/test_control_plane.py`
  - Control-plane proxy behavior and edge inventory tests.
- `console/frontend/src/App.tsx`
  - Workspace task submission, edge selection lifecycle, failure rendering.
- `console/frontend/src/App.test.tsx`
  - App-level workflow and edge-availability tests.
- `console/frontend/src/pages/WorkspacePage.tsx`
  - Workspace UI for source selection, broadcast copy, and error messaging.
- `edge-agent/app/classification_contract.py`
  - Canonical label whitelist and normalization.
- `edge-agent/app/traffic_tokenizer.py`
  - Prompt label vocabulary.
- `edge-agent/tests/test_classification_contract.py`
  - Contract-level label normalization tests.

## Task 1: Lock Single-Edge Backend Behavior With Red Tests

**Files:**
- Modify: `console/backend/tests/test_demo_samples.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Test: backend tests above

- [ ] **Step 1: Add a test proving the default edge URL map only exposes `edge1`**

Expected contract:

- no implicit `edge2`
- no implicit `edge3`

- [ ] **Step 2: Add a test proving demo detection rejects an unavailable selected edge**

Scenario:

- current `EDGE_URL_MAP` contains only `edge1`
- request payload selects `edge3`
- API should fail instead of queuing a task

- [ ] **Step 3: Replace the existing fallback test with a red test that requires `failed` on edge HTTP error**

Current wrong behavior:

- `httpx.HTTPError` -> mock completed result

Required behavior:

- `httpx.HTTPError` -> task `failed`
- no synthetic `result`

- [ ] **Step 4: Add a test proving `/api/edges` filters central inventory down to currently routable edges**

Scenario:

- central returns `edge1`, `edge2`, `edge3`
- current console route map only knows `edge1`
- `/api/edges` must return only `edge1`

- [ ] **Step 5: Run the targeted backend tests and confirm they fail before implementation**

Run:

```bash
rtk pytest /root/anxun/console/backend/tests/test_demo_samples.py -q
rtk pytest /root/anxun/console/backend/tests/test_control_plane.py -q
```

Expected:

```text
FAIL
```

because the current implementation still exposes fake extra edges and still falls back to mock success.

## Task 2: Fix Backend Routing Truth And Remove Mock Success

**Files:**
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/app/edge_routing.py`
- Test: `console/backend/tests/test_demo_samples.py`
- Test: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Refactor edge URL map construction to be explicit**

Implementation requirements:

- default map contains only `edge1`
- only parse additional edges from explicit `EDGE_URL_MAP`
- remove hard-coded `edge-agent-edge2` / `edge-agent-edge3` defaults

- [ ] **Step 2: Add a helper for currently routable edge IDs**

Use it to keep edge filtering logic readable and testable.

- [ ] **Step 3: Change `_process_single_edge_detection()` so `httpx.HTTPError` returns `failed`**

Required fields:

- `status: failed`
- useful `error`
- no generated mock result

- [ ] **Step 4: Ensure `process_detection()` propagates unreachable-edge failures to task state**

Required state:

- `status = failed`
- `stage = failed`
- user-facing `message` includes a meaningful reason

- [ ] **Step 5: Filter `/api/edges` against routable edges**

Only the intersection of:

- current central inventory
- current route map

should be returned for task creation UX.

- [ ] **Step 6: Run the targeted backend tests again**

Run:

```bash
rtk pytest /root/anxun/console/backend/tests/test_demo_samples.py -q
rtk pytest /root/anxun/console/backend/tests/test_control_plane.py -q
```

Expected:

```text
PASS
```

- [ ] **Step 7: Perform minimal runtime verification**

Run:

```bash
rtk proxy curl -s http://localhost:3000/api/edges
```

Expected:

- only currently routable single-edge entries are returned

## Task 3: Lock Frontend Single-Edge UX With Red Tests

**Files:**
- Modify: `console/frontend/src/App.test.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add a test proving invalid `selectedEdgeId` falls back to the first valid edge**

Scenario:

- initial edge load includes more than one edge
- later load contains only `edge1`
- selected edge must snap back to `edge1`

- [ ] **Step 2: Add a test proving the workspace uses only currently available edges for demo dispatch**

Scenario:

- `getEdges()` resolves to a single edge
- demo start should send only that edge as target/broadcast scope

- [ ] **Step 3: Add a test proving a failed task does not masquerade as a completed archive**

Scenario:

- task status becomes `failed`
- UI must keep failure state visible
- archive success snapshot must not render

- [ ] **Step 4: Add a test proving explicit failure reasons remain visible to the user**

Example message:

- `edge3 不可达`

- [ ] **Step 5: Run the targeted frontend test file and confirm failure first**

Run:

```bash
rtk npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected:

```text
FAIL
```

because current state management does not treat edge availability as a hard constraint for task creation UX.

## Task 4: Fix Frontend Edge Selection And Failure Rendering

**Files:**
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/pages/WorkspacePage.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Constrain `selectedEdgeId` to the current `edges` list**

When edge inventory changes:

- keep current selection if still valid
- otherwise fall back to first available edge

- [ ] **Step 2: Ensure demo dispatch uses only the filtered `edges` list**

`broadcastEdgeIds` must be derived only from currently routable edges.

- [ ] **Step 3: Improve failed-task rendering**

Required UX:

- preserve specific backend error text
- do not imply success or archive readiness

- [ ] **Step 4: Adjust workspace copy for single-edge reality**

The workspace should not imply multi-edge fan-out when only one edge is available.

- [ ] **Step 5: Run the targeted frontend tests again**

Run:

```bash
rtk npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected:

```text
PASS
```

## Task 5: Lock Label Normalization With Red Edge-Agent Tests

**Files:**
- Modify: `edge-agent/tests/test_classification_contract.py`
- Test: `edge-agent/tests/test_classification_contract.py`

- [ ] **Step 1: Add tests for typo and alias normalization**

Required red cases:

- `mailware` -> `Malware`
- `malware` -> `Malware`
- `C&C` -> `C2`
- `Other` -> `Suspicious`

- [ ] **Step 2: Add a test for the project decision on `Botnet` normalization**

Pick the canonical target label and lock it with a test.

- [ ] **Step 3: Run the contract tests and confirm they fail before implementation**

Run:

```bash
rtk pytest /root/anxun/edge-agent/tests/test_classification_contract.py -q
```

Expected:

```text
FAIL
```

because current parsing only accepts exact whitelist labels.

## Task 6: Implement Canonical Label Normalization

**Files:**
- Modify: `edge-agent/app/classification_contract.py`
- Modify: `edge-agent/app/traffic_tokenizer.py`
- Test: `edge-agent/tests/test_classification_contract.py`

- [ ] **Step 1: Add a normalization layer before whitelist validation**

Implement:

- lower/trim normalization
- alias map
- canonical output labels

- [ ] **Step 2: Align tokenizer prompt vocabulary with canonical labels**

The prompt must not keep encouraging labels outside the contract.

- [ ] **Step 3: Run edge-agent contract tests again**

Run:

```bash
rtk pytest /root/anxun/edge-agent/tests/test_classification_contract.py -q
```

Expected:

```text
PASS
```

## Task 7: Perform End-to-End Minimal Validation With `Tinba.pcap`

**Files:**
- No code changes expected
- Validation only

- [ ] **Step 1: Confirm service state**

Run:

```bash
rtk docker compose ps
```

- [ ] **Step 2: Confirm the single-edge route view**

Run:

```bash
rtk proxy curl -s http://localhost:3000/api/edges
```

Expected:

- only `edge1` is routable

- [ ] **Step 3: Re-run a `Tinba.pcap` detection through the workspace**

Expected:

- task goes only to `edge1`
- no route to `edge3`
- no mock success fallback

- [ ] **Step 4: Confirm the task outcome is truthful**

If success:

- result came from real edge processing
- central receives fresh report/event

If failure:

- UI shows explicit failure reason
- no completed archive snapshot is shown

- [ ] **Step 5: Inspect recent logs**

Run:

```bash
rtk docker logs --tail 200 tanwei-console
rtk docker logs --tail 200 tanwei-edge-agent
rtk docker logs --tail 200 tanwei-central-agent
```

Expected:

- no `using mock result`
- truthful success or truthful failure only

## Task 8: Run Final Regression Slice

**Files:**
- No additional file edits expected

- [ ] **Step 1: Run backend regression slice**

```bash
rtk pytest /root/anxun/console/backend/tests/test_demo_samples.py -q
rtk pytest /root/anxun/console/backend/tests/test_control_plane.py -q
```

- [ ] **Step 2: Run frontend regression slice**

```bash
rtk npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

- [ ] **Step 3: Run edge-agent regression slice**

```bash
rtk pytest /root/anxun/edge-agent/tests/test_classification_contract.py -q
```

- [ ] **Step 4: Record residual risks**

Examples:

- central inventory still contains historical non-routable edges for archival read paths
- `Botnet` canonical mapping may need later product confirmation if downstream analytics depend on it

## Execution Notes

- Do not modify unrelated docs.
- All shell commands must use `rtk`.
- All file edits must use `apply_patch`.
- Follow task order strictly.
- After each task, report:
  1. changed files
  2. tests run
  3. blockers
  4. next step
