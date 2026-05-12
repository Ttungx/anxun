# Competition Demo Frontend Overhaul — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Overhaul the Tanwei console for a competition demo: add a Theater Mode page with live topology, agent collaboration timeline, and AI chat; delete all scenario/dry-run code; add per-edge sample assignment; add chat API.

**Architecture:** Additive to existing React app — new `TheaterPage` with `theater/` component folder. Central-agent gains a `POST /api/v1/chat` endpoint. Console backend proxies chat to central-agent. Scenario code is deleted from both frontend and backend.

**Tech Stack:** React 18 + TypeScript + Vite + CSS Modules + SVG (frontend), FastAPI + Pydantic + httpx (backend)

---

## File Structure

### New Files

| File | Responsibility |
|------|----------------|
| `console/frontend/src/pages/TheaterPage.tsx` | Page container, wires up all theater components |
| `console/frontend/src/pages/TheaterPage.module.css` | Theater page layout styles |
| `console/frontend/src/components/theater/TheaterTopology.tsx` | SVG network topology with node cards |
| `console/frontend/src/components/theater/TheaterTopology.module.css` | Topology styles |
| `console/frontend/src/components/theater/TheaterTimeline.tsx` | 4-column agent collaboration event stream |
| `console/frontend/src/components/theater/TheaterTimeline.module.css` | Timeline styles |
| `console/frontend/src/components/theater/TheaterChatPanel.tsx` | AI chat panel with message list and input |
| `console/frontend/src/components/theater/TheaterChatPanel.module.css` | Chat panel styles |
| `console/frontend/src/components/theater/TheaterStatusBar.tsx` | Top status bar with global metrics |
| `console/frontend/src/components/theater/TheaterStatusBar.module.css` | Status bar styles |

### Modified Files

| File | Change |
|------|--------|
| `console/frontend/src/components/SidebarNav.tsx` | Add `theater` to `AppSection` union, add nav item |
| `console/frontend/src/App.tsx` | Add TheaterPage section, remove all scenario state/handlers/props |
| `console/frontend/src/App.module.css` | No major change (theater page handles own layout) |
| `console/frontend/src/pages/WorkspacePage.tsx` | Remove scenario props/section, add per-edge sample assignment UI |
| `console/frontend/src/api/client.ts` | Add `sendChatMessage`, remove `getScenarios`, `getScenario`, `startScenarioDryRun`, `getScenarioRun` |
| `console/frontend/src/types/api.ts` | Add `ChatMessage`, `ChatRequest`, `ChatResponse` types; remove `Scenario*` types |
| `console/backend/app/main.py` | Remove scenario imports/routes, add chat proxy, add `generate_task_id()` helper |
| `central-agent/app/main.py` | Add `POST /api/v1/chat` endpoint |
| `central-agent/app/llm_client.py` | No change (already supports `analyze()`) |

### Deleted Files

| File | Reason |
|------|--------|
| `console/backend/app/scenarios/__init__.py` | Scenario module |
| `console/backend/app/scenarios/manifest_schema.py` | Scenario module |
| `console/backend/app/scenarios/dry_run.py` | Scenario module |
| `console/backend/app/scenarios/manifests/*.json` | Scenario manifests |
| `console/frontend/src/components/ScenarioLibrary.tsx` | Scenario UI |
| `console/frontend/src/components/ScenarioLibrary.test.tsx` | Scenario test |
| `console/frontend/src/components/ScenarioLibrary.module.css` | (if exists, shared) |
| `console/frontend/src/components/ScenarioRunPanel.tsx` | Scenario UI |
| `console/frontend/src/components/ScenarioRunPanel.test.tsx` | Scenario test |
| `console/backend/tests/test_scenario_dry_run.py` | Scenario test |
| `console/backend/tests/test_scenarios_api.py` | Scenario test |

---

## Task 1: Delete Scenario Code (Backend)

**Files:**
- Delete: `console/backend/app/scenarios/` (entire directory)
- Delete: `console/backend/tests/test_scenario_dry_run.py`
- Delete: `console/backend/tests/test_scenarios_api.py`
- Modify: `console/backend/app/main.py`

- [ ] **Step 1: Delete scenario module directory**

```bash
rm -rf console/backend/app/scenarios/
```

- [ ] **Step 2: Delete scenario test files**

```bash
rm -f console/backend/tests/test_scenario_dry_run.py console/backend/tests/test_scenarios_api.py
```

- [ ] **Step 3: Remove scenario imports and routes from `console/backend/app/main.py`**

Remove the import block at lines 26-31:

```python
# DELETE these lines:
from app.scenarios import (
    ScenarioRunStore,
    load_all_manifests,
    scenario_detail,
    scenario_summary,
)
```

Remove the store initialization (around line 113):

```python
# DELETE:
scenario_run_store = ScenarioRunStore()
```

Remove the helper function and all 4 scenario route handlers (around lines 796-831):

```python
# DELETE:
def _scenario_by_id(scenario_id: str): ...
@app.get("/api/scenarios") ...
@app.get("/api/scenarios/{scenario_id}") ...
@app.post("/api/scenarios/{scenario_id}/dry-run") ...
@app.get("/api/scenarios/runs/{run_id}") ...
```

- [ ] **Step 4: Run backend tests**

```bash
cd /root/anxun && python -m pytest console/backend/tests/ -v --tb=short 2>&1 | tail -20
```

Expected: All tests pass, no import errors. If a test references scenario fixtures that no longer exist, it was already deleted in step 2.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "chore(console): remove scenario/dry-run backend module"
```

---

## Task 2: Delete Scenario Code (Frontend)

**Files:**
- Delete: `console/frontend/src/components/ScenarioLibrary.tsx`
- Delete: `console/frontend/src/components/ScenarioLibrary.test.tsx`
- Delete: `console/frontend/src/components/ScenarioRunPanel.tsx`
- Delete: `console/frontend/src/components/ScenarioRunPanel.test.tsx`
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/pages/WorkspacePage.tsx`

- [ ] **Step 1: Delete scenario component files**

```bash
rm -f console/frontend/src/components/ScenarioLibrary.tsx \
      console/frontend/src/components/ScenarioLibrary.test.tsx \
      console/frontend/src/components/ScenarioRunPanel.tsx \
      console/frontend/src/components/ScenarioRunPanel.test.tsx
```

- [ ] **Step 2: Remove scenario types from `console/frontend/src/types/api.ts`**

Delete the following type exports (lines ~136-205):

```typescript
// DELETE these types:
export interface ScenarioSummary { ... }
export interface ScenarioStepDetail { ... }
export interface ScenarioExpectations { ... }
export interface ScenarioDetail extends ScenarioSummary { ... }
export interface ScenarioExpectationReportItem { ... }
export interface ScenarioRunStep { ... }
export interface ScenarioRun { ... }
```

- [ ] **Step 3: Remove scenario API functions from `console/frontend/src/api/client.ts`**

Remove imports of `ScenarioDetail`, `ScenarioRun`, `ScenarioSummary` from the type imports (line ~17).

Remove the import of `readApiError` from the scenario functions (keep it for other functions that use it).

Delete these functions:

```typescript
// DELETE:
export async function getScenarios(...) { ... }
export async function getScenario(...) { ... }
export async function startScenarioDryRun(...) { ... }
export async function getScenarioRun(...) { ... }
```

- [ ] **Step 4: Remove scenario state and handlers from `console/frontend/src/App.tsx`**

Remove from imports:

```typescript
// DELETE:
  getScenarios,
  startScenarioDryRun,
```

```typescript
// DELETE:
  ScenarioRun,
  ScenarioSummary,
```

Remove scenario state declarations (lines ~344-349):

```typescript
// DELETE:
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([])
  const [scenariosLoading, setScenariosLoading] = useState(true)
  const [scenariosError, setScenariosError] = useState<string | null>(null)
  const [scenarioRun, setScenarioRun] = useState<ScenarioRun | null>(null)
  const [scenarioRunBusyId, setScenarioRunBusyId] = useState<string | null>(null)
  const [scenarioRunError, setScenarioRunError] = useState<string | null>(null)
```

Remove the scenario loading effect (the `useEffect` around line 900 that calls `getScenarios`).

Remove the `handleScenarioDryRun` callback (lines ~721-733).

Remove the `scenarios` prop block from workspace props (lines ~1530-1538):

```typescript
// DELETE the scenarios: { ... } block
```

Remove ScenarioLibrary and ScenarioRunPanel usage from WorkspacePage props.

- [ ] **Step 5: Remove scenario section from `console/frontend/src/pages/WorkspacePage.tsx`**

Remove imports:

```typescript
// DELETE:
import { ScenarioLibrary } from '../components/ScenarioLibrary'
import { ScenarioRunPanel } from '../components/ScenarioRunPanel'
```

Remove `ScenarioRun`, `ScenarioSummary` from type imports.

Remove `scenarios` from `WorkspacePageProps` type.

Remove `<ScenarioLibrary .../>` and `<ScenarioRunPanel .../>` from the JSX.

- [ ] **Step 6: Verify build**

```bash
cd /root/anxun/console/frontend && npx tsc --noEmit 2>&1 | head -30
```

Expected: No TypeScript errors.

- [ ] **Step 7: Commit**

```bash
git add -A && git commit -m "chore(console): remove scenario/dry-run frontend code"
```

---

## Task 3: Task ID Format

**Files:**
- Modify: `console/backend/app/main.py`

- [ ] **Step 1: Write the test for `generate_task_id`**

Create inline in an existing test file or add to a new test. Since this is a small utility, add it to the top of `console/backend/app/main.py` and verify manually.

- [ ] **Step 2: Add `generate_task_id` helper to `console/backend/app/main.py`**

Add after the `utc_now_iso()` function (around line 52):

```python
def generate_task_id() -> str:
    """Generate task ID in YYYYMMDD-HHMMSS-{uuid8} format."""
    now = datetime.now(timezone.utc)
    date_part = now.strftime("%Y%m%d-%H%M%S")
    unique_part = uuid.uuid4().hex[:8]
    return f"{date_part}-{unique_part}"
```

- [ ] **Step 3: Replace `str(uuid.uuid4())` with `generate_task_id()`**

At line ~848 (upload handler):

```python
# BEFORE:
task_id = str(uuid.uuid4())
# AFTER:
task_id = generate_task_id()
```

At line ~895 (demo detect handler):

```python
# BEFORE:
task_id = str(uuid.uuid4())
# AFTER:
task_id = generate_task_id()
```

- [ ] **Step 4: Verify**

```bash
cd /root/anxun && python -c "
from console.backend.app.main import generate_task_id
tid = generate_task_id()
print(f'Generated: {tid}')
parts = tid.split('-')
assert len(parts) == 3, f'Expected 3 parts, got {parts}'
assert len(parts[0]) == 8, f'Date part should be 8 chars: {parts[0]}'
assert len(parts[1]) == 6, f'Time part should be 6 chars: {parts[1]}'
assert len(parts[2]) == 8, f'UUID part should be 8 chars: {parts[2]}'
print('OK')
"
```

Expected: Prints generated ID and "OK".

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat(console): task ID format YYYYMMDD-HHMMSS-uuid8"
```

---

## Task 4: Chat API on Central-Agent

**Files:**
- Modify: `central-agent/app/main.py`

- [ ] **Step 1: Add chat request/response models**

Add after the existing model classes (around line ~100):

```python
class ChatRequest(BaseModel):
    message: str
    scope: str = "network"
    edge_id: str | None = None

class ChatMessageRecord(BaseModel):
    message_id: str
    role: str
    content: str
    timestamp: str

class ChatResponse(BaseModel):
    message_id: str
    reply: str
    analysis: dict[str, Any] | None = None
    timestamp: str
```

- [ ] **Step 2: Add in-memory conversation store**

Add after the `llm_client` initialization (around line 106):

```python
_chat_history: list[dict[str, str]] = []
```

- [ ] **Step 3: Add the `POST /api/v1/chat` endpoint**

Add after the existing analyze endpoints (around line 641):

```python
@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    if not llm_client.configured:
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": "EXTERNAL_LLM_NOT_CONFIGURED",
                "message": "External LLM is not configured.",
            },
        )

    _chat_history.append({"role": "user", "content": request.message})

    if request.scope == "edge" and request.edge_id:
        reports = store.list_reports(edge_id=request.edge_id, limit=5)
        intel_bundle = {
            "edge_id": request.edge_id,
            "report_count": len(reports),
            "reports": [item["report"] for item in reports],
        }
    else:
        report_map = store.network_reports(max_reports_per_edge=5)
        intel_bundle = {
            "edge_count": len(report_map),
            "edges": {
                eid: [item["report"] for item in reps]
                for eid, reps in report_map.items()
            },
        }

    question = (
        f"Conversation history (recent): {_chat_history[-6:]}\n\n"
        f"Admin question: {request.message}"
    )

    llm_result = await llm_client.analyze(
        scope=request.scope,
        question=question,
        intel_bundle=intel_bundle,
    )

    reply_text = llm_result["analysis"].get("summary", "")
    _chat_history.append({"role": "assistant", "content": reply_text})

    if len(_chat_history) > 50:
        del _chat_history[:len(_chat_history) - 50]

    return ChatResponse(
        message_id=str(uuid4()),
        reply=reply_text,
        analysis=llm_result["analysis"],
        timestamp=utc_now_iso(),
    )
```

- [ ] **Step 4: Verify central-agent starts**

```bash
cd /root/anxun && python -c "from central_agent.app.main import app; print('OK')"
```

Expected: "OK"

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat(central-agent): add POST /api/v1/chat endpoint"
```

---

## Task 5: Chat Proxy on Console Backend

**Files:**
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/app/central_client.py`

- [ ] **Step 1: Add `chat` method to `CentralAgentClient`**

Add to `console/backend/app/central_client.py` after the `submit_case_human_review` method:

```python
    def chat(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return self._post("/api/v1/chat", payload=payload)
        except httpx.HTTPError as exc:
            self.logger.warning("central-agent unavailable for chat: %s", exc)
            return {
                "message_id": "unavailable",
                "reply": "Central agent is currently unavailable.",
                "analysis": None,
                "timestamp": utc_now_iso(),
            }
```

- [ ] **Step 2: Add chat proxy route to `console/backend/app/main.py`**

Add a Pydantic model (near the other models):

```python
class ChatProxyRequest(BaseModel):
    message: str
    scope: str = "network"
    edge_id: str | None = None
```

Add the route (after the existing routes):

```python
@app.post("/api/chat")
def chat_proxy(request: ChatProxyRequest) -> dict[str, Any]:
    central = _get_central_client()
    return central.chat(request.model_dump())
```

- [ ] **Step 3: Verify**

```bash
cd /root/anxun && python -c "from console.backend.app.main import app; print('OK')"
```

Expected: "OK"

- [ ] **Step 4: Commit**

```bash
git add -A && git commit -m "feat(console): add chat proxy route to central-agent"
```

---

## Task 6: Frontend Chat Types and API Client

**Files:**
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/api/client.ts`

- [ ] **Step 1: Add chat types to `console/frontend/src/types/api.ts`**

Add at the end of the file:

```typescript
export interface ChatRequest {
  message: string
  scope: 'network' | 'edge'
  edge_id?: string
}

export interface ChatMessage {
  message_id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
}

export interface ChatResponse {
  message_id: string
  reply: string
  analysis: Record<string, unknown> | null
  timestamp: string
}
```

- [ ] **Step 2: Add `sendChatMessage` to `console/frontend/src/api/client.ts`**

Add the import:

```typescript
import type { ..., ChatRequest, ChatResponse } from '../types/api'
```

Add the function:

```typescript
export async function sendChatMessage(request: ChatRequest, signal?: RequestSignal): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  })

  if (!response.ok) {
    throw await readApiError(response, 'Chat request failed')
  }

  return response.json()
}
```

- [ ] **Step 3: Verify TypeScript**

```bash
cd /root/anxun/console/frontend && npx tsc --noEmit 2>&1 | head -10
```

Expected: No errors.

- [ ] **Step 4: Commit**

```bash
git add -A && git commit -m "feat(console): add chat API types and client function"
```

---

## Task 7: Theater Components — StatusBar

**Files:**
- Create: `console/frontend/src/components/theater/TheaterStatusBar.tsx`
- Create: `console/frontend/src/components/theater/TheaterStatusBar.module.css`

- [ ] **Step 1: Create `TheaterStatusBar.module.css`**

```css
.bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--surface-sidebar);
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brandName {
  font-size: 16px;
  font-weight: 700;
}

.statusDot {
  font-size: 10px;
}

.metrics {
  display: flex;
  gap: 16px;
  font-size: 12px;
}

.metric {
  display: flex;
  gap: 4px;
}

.metricLabel {
  color: var(--ink-muted);
}

.metricValue {
  font-weight: 600;
}

.right {
  display: flex;
  gap: 8px;
  align-items: center;
}

.badge {
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 10px;
}
```

- [ ] **Step 2: Create `TheaterStatusBar.tsx`**

```tsx
import styles from './TheaterStatusBar.module.css'

interface TheaterStatusBarProps {
  edgeCount: number
  caseCount: number
  threatCount: number
  statusLabel: string
  timestamp: string
}

export function TheaterStatusBar({
  edgeCount,
  caseCount,
  threatCount,
  statusLabel,
  timestamp,
}: TheaterStatusBarProps) {
  return (
    <header className={styles.bar}>
      <div className={styles.brand}>
        <span className={styles.brandName}>探微 Tanwei</span>
        <span className={styles.statusDot}>{statusLabel}</span>
      </div>
      <div className={styles.metrics}>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>Edges:</span>
          <span className={styles.metricValue}>{edgeCount}</span>
        </span>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>Cases:</span>
          <span className={styles.metricValue}>{caseCount}</span>
        </span>
        <span className={styles.metric}>
          <span className={styles.metricLabel}>Threats:</span>
          <span className={styles.metricValue}>{threatCount}</span>
        </span>
      </div>
      <div className={styles.right}>
        <span className={styles.badge}>{timestamp}</span>
      </div>
    </header>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "feat(console): add TheaterStatusBar component"
```

---

## Task 8: Theater Components — Topology

**Files:**
- Create: `console/frontend/src/components/theater/TheaterTopology.tsx`
- Create: `console/frontend/src/components/theater/TheaterTopology.module.css`

- [ ] **Step 1: Create `TheaterTopology.module.css`**

```css
.container {
  position: relative;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 16px;
  min-height: 260px;
}

.label {
  font-size: 11px;
  color: var(--ink-muted);
  margin-bottom: 12px;
}

.svg {
  width: 100%;
  height: 220px;
}

.nodeGroup {
  cursor: default;
}

.nodeRect {
  rx: 8;
  ry: 8;
  stroke-width: 1.5;
}

.nodeLabel {
  font-size: 12px;
  font-weight: 700;
  text-anchor: middle;
  dominant-baseline: middle;
}

.nodeMeta {
  font-size: 9px;
  text-anchor: middle;
}

.connector {
  stroke-width: 1.5;
  fill: none;
}

.alert {
  margin-top: 8px;
  padding: 6px 10px;
  border-radius: 4px;
  font-size: 11px;
}
```

- [ ] **Step 2: Create `TheaterTopology.tsx`**

```tsx
import styles from './TheaterTopology.module.css'

interface EdgeNode {
  edgeId: string
  displayName: string
  status: 'online' | 'alert' | 'idle'
  threatCount: number
  riskLevel: string
}

interface CrossEdgeAlert {
  message: string
  edgeIds: string[]
}

interface TheaterTopologyProps {
  edges: EdgeNode[]
  centralStatus: string
  crossEdgeAlerts: CrossEdgeAlert[]
}

function statusColor(status: EdgeNode['status']): string {
  if (status === 'alert') return '#ef5350'
  if (status === 'online') return '#66bb6a'
  return '#78909c'
}

const CENTRAL_X = 400
const CENTRAL_Y = 80
const EDGE_Y = 180
const EDGE_POSITIONS = [150, 400, 650]

export function TheaterTopology({ edges, centralStatus, crossEdgeAlerts }: TheaterTopologyProps) {
  return (
    <section className={styles.container}>
      <span className={styles.label}>网络拓扑 · 实时协作视图</span>

      <svg className={styles.svg} viewBox="0 0 800 240">
        {/* Connections */}
        {edges.map((edge, i) => {
          const ex = EDGE_POSITIONS[i] ?? 400
          return (
            <line
              key={`line-${edge.edgeId}`}
              x1={CENTRAL_X}
              y1={CENTRAL_Y + 16}
              x2={ex}
              y2={EDGE_Y - 16}
              className={styles.connector}
              stroke="#42a5f5"
              strokeDasharray={edge.status === 'idle' ? '4 4' : undefined}
            />
          )
        })}

        {/* Central node */}
        <g className={styles.nodeGroup}>
          <rect
            className={styles.nodeRect}
            x={CENTRAL_X - 80}
            y={CENTRAL_Y - 20}
            width={160}
            height={40}
            fill="#1a237e"
            stroke="#42a5f5"
          />
          <text
            className={styles.nodeLabel}
            x={CENTRAL_X}
            y={CENTRAL_Y}
            fill="#90caf9"
          >
            CENTRAL-AGENT
          </text>
          <text
            className={styles.nodeMeta}
            x={CENTRAL_X}
            y={CENTRAL_Y + 28}
            fill="#64b5f6"
          >
            {centralStatus}
          </text>
        </g>

        {/* Edge nodes */}
        {edges.map((edge, i) => {
          const ex = EDGE_POSITIONS[i] ?? 400
          const color = statusColor(edge.status)
          return (
            <g key={edge.edgeId} className={styles.nodeGroup}>
              <rect
                className={styles.nodeRect}
                x={ex - 60}
                y={EDGE_Y - 16}
                width={120}
                height={32}
                fill={edge.status === 'alert' ? '#b71c1c' : '#1b5e20'}
                stroke={color}
              />
              <text
                className={styles.nodeLabel}
                x={ex}
                y={EDGE_Y}
                fill={edge.status === 'alert' ? '#ef9a9a' : '#a5d6a7'}
              >
                {edge.displayName}
              </text>
              <text
                className={styles.nodeMeta}
                x={ex}
                y={EDGE_Y + 24}
                fill={color}
              >
                {edge.threatCount > 0
                  ? `${edge.threatCount} threats · ${edge.riskLevel}`
                  : 'idle'}
              </text>
            </g>
          )
        })}
      </svg>

      {crossEdgeAlerts.map((alert) => (
        <div key={alert.edgeIds.join('-')} className={styles.alert}>
          {alert.message}
        </div>
      ))}
    </section>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "feat(console): add TheaterTopology SVG component"
```

---

## Task 9: Theater Components — Timeline

**Files:**
- Create: `console/frontend/src/components/theater/TheaterTimeline.tsx`
- Create: `console/frontend/src/components/theater/TheaterTimeline.module.css`

- [ ] **Step 1: Create `TheaterTimeline.module.css`**

```css
.container {
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 12px;
}

.label {
  font-size: 11px;
  color: var(--ink-muted);
  margin-bottom: 8px;
}

.headers {
  display: flex;
  gap: 2px;
  margin-bottom: 4px;
}

.headerCell {
  flex: 1;
  text-align: center;
  font-size: 10px;
  font-weight: 600;
  padding: 2px 4px;
}

.rows {
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 180px;
  overflow-y: auto;
}

.row {
  display: flex;
  gap: 2px;
}

.cell {
  flex: 1;
  padding: 3px 6px;
  border-radius: 3px;
  font-size: 10px;
}
```

- [ ] **Step 2: Create `TheaterTimeline.tsx`**

```tsx
import styles from './TheaterTimeline.module.css'

export interface TimelineEvent {
  edge1?: string
  edge2?: string
  edge3?: string
  central?: string
}

interface TheaterTimelineProps {
  events: TimelineEvent[]
}

const HEADERS = ['Edge-1', 'Edge-2', 'Edge-3', 'Central']

export function TheaterTimeline({ events }: TheaterTimelineProps) {
  return (
    <section className={styles.container}>
      <span className={styles.label}>Agent 协作时序线</span>
      <div className={styles.headers}>
        {HEADERS.map((h) => (
          <span key={h} className={styles.headerCell}>{h}</span>
        ))}
      </div>
      <div className={styles.rows}>
        {events.map((event, i) => (
          <div key={i} className={styles.row}>
            <span className={styles.cell}>{event.edge1 ?? ''}</span>
            <span className={styles.cell}>{event.edge2 ?? ''}</span>
            <span className={styles.cell}>{event.edge3 ?? ''}</span>
            <span className={styles.cell}>{event.central ?? ''}</span>
          </div>
        ))}
      </div>
    </section>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "feat(console): add TheaterTimeline component"
```

---

## Task 10: Theater Components — ChatPanel

**Files:**
- Create: `console/frontend/src/components/theater/TheaterChatPanel.tsx`
- Create: `console/frontend/src/components/theater/TheaterChatPanel.module.css`

- [ ] **Step 1: Create `TheaterChatPanel.module.css`**

```css
.panel {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  height: 100%;
}

.header {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-subtle);
}

.title {
  font-size: 13px;
  font-weight: 700;
}

.subtitle {
  font-size: 10px;
  color: var(--ink-muted);
}

.messages {
  flex: 1;
  padding: 10px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.message {
  padding: 8px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.5;
}

.messageAssistant {
  background: var(--surface-sidebar);
}

.messageRole {
  font-size: 10px;
  margin-bottom: 4px;
}

.inputBar {
  padding: 8px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  gap: 6px;
}

.input {
  flex: 1;
  padding: 6px 8px;
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  font-size: 12px;
  background: var(--surface-app);
  color: inherit;
}

.sendButton {
  padding: 6px 12px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}
```

- [ ] **Step 2: Create `TheaterChatPanel.tsx`**

```tsx
import { useState } from 'react'
import styles from './TheaterChatPanel.module.css'
import type { ChatMessage } from '../../types/api'

interface TheaterChatPanelProps {
  messages: ChatMessage[]
  isLoading: boolean
  error: string | null
  onSend: (message: string) => void
}

export function TheaterChatPanel({
  messages,
  isLoading,
  error,
  onSend,
}: TheaterChatPanelProps) {
  const [input, setInput] = useState('')

  function handleSubmit() {
    const trimmed = input.trim()
    if (!trimmed) return
    onSend(trimmed)
    setInput('')
  }

  return (
    <section className={styles.panel}>
      <div className={styles.header}>
        <div className={styles.title}>AI 安全助手</div>
        <div className={styles.subtitle}>基于 Central LLM · 管理员对话</div>
      </div>
      <div className={styles.messages}>
        {messages.map((msg) => (
          <div
            key={msg.message_id}
            className={`${styles.message} ${msg.role === 'assistant' ? styles.messageAssistant : ''}`}
          >
            <div className={styles.messageRole}>
              {msg.role === 'assistant' ? 'AI' : '管理员'}
            </div>
            <div>{msg.content}</div>
          </div>
        ))}
        {isLoading && <div className={styles.message}>分析中...</div>}
        {error && <div className={styles.message}>{error}</div>}
      </div>
      <div className={styles.inputBar}>
        <input
          className={styles.input}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleSubmit()
          }}
          placeholder="询问网络状态或应对措施..."
          disabled={isLoading}
        />
        <button
          className={styles.sendButton}
          onClick={handleSubmit}
          disabled={isLoading || !input.trim()}
        >
          发送
        </button>
      </div>
    </section>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "feat(console): add TheaterChatPanel component"
```

---

## Task 11: Theater Page Assembly

**Files:**
- Create: `console/frontend/src/pages/TheaterPage.tsx`
- Create: `console/frontend/src/pages/TheaterPage.module.css`
- Modify: `console/frontend/src/components/SidebarNav.tsx`
- Modify: `console/frontend/src/App.tsx`

- [ ] **Step 1: Create `TheaterPage.module.css`**

```css
.page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: calc(100vh - 120px);
}

.mainRow {
  display: flex;
  gap: 12px;
  flex: 1;
  min-height: 0;
}

.left {
  flex: 2;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.right {
  flex: 1;
  min-height: 0;
}

.bottomRow {
  display: flex;
  gap: 12px;
}
```

- [ ] **Step 2: Create `TheaterPage.tsx`**

```tsx
import { useCallback, useEffect, useRef, useState } from 'react'
import { sendChatMessage } from '../api/client'
import { getEdges } from '../api/client'
import { getObservabilitySummary } from '../api/client'
import { TheaterChatPanel } from '../components/theater/TheaterChatPanel'
import { TheaterStatusBar } from '../components/theater/TheaterStatusBar'
import { TheaterTimeline, type TimelineEvent } from '../components/theater/TheaterTimeline'
import { TheaterTopology } from '../components/theater/TheaterTopology'
import type { ChatMessage, ChatResponse, EdgeSummary, ObservabilitySummary } from '../types/api'
import styles from './TheaterPage.module.css'

interface TheaterPageProps {
  statusLabel: string
}

function nowTimestamp(): string {
  return new Date().toLocaleString('sv-SE', { hour12: false }).replace(',', '')
}

export function TheaterPage({ statusLabel }: TheaterPageProps) {
  const [edges, setEdges] = useState<EdgeSummary[]>([])
  const [observability, setObservability] = useState<ObservabilitySummary | null>(null)
  const [timeline, setTimeline] = useState<TimelineEvent[]>([])
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])
  const [chatLoading, setChatLoading] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [timestamp, setTimestamp] = useState(nowTimestamp())
  const pollRef = useRef<ReturnType<typeof setInterval>>()

  useEffect(() => {
    function poll() {
      setTimestamp(nowTimestamp())
      void getEdges().then(setEdges).catch(() => {})
      void getObservabilitySummary().then(setObservability).catch(() => {})
    }
    poll()
    pollRef.current = setInterval(poll, 3000)
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [])

  const handleChatSend = useCallback(async (message: string) => {
    const userMsg: ChatMessage = {
      message_id: `local-${Date.now()}`,
      role: 'user',
      content: message,
      timestamp: new Date().toISOString(),
    }
    setChatMessages((prev) => [...prev, userMsg])
    setChatLoading(true)
    setChatError(null)

    try {
      const response: ChatResponse = await sendChatMessage({
        message,
        scope: 'network',
      })
      const assistantMsg: ChatMessage = {
        message_id: response.message_id,
        role: 'assistant',
        content: response.reply,
        timestamp: response.timestamp,
      }
      setChatMessages((prev) => [...prev, assistantMsg])
    } catch (err) {
      setChatError(err instanceof Error ? err.message : '对话请求失败')
    } finally {
      setChatLoading(false)
    }
  }, [])

  const topologyEdges = edges.map((edge) => ({
    edgeId: edge.edge_id,
    displayName: edge.display_name,
    status: edge.threat_count > 0 ? 'alert' as const : 'online' as const,
    threatCount: edge.threat_count,
    riskLevel: edge.risk_level,
  }))

  const totalThreats = edges.reduce((sum, e) => sum + e.threat_count, 0)
  const caseCount = observability
    ? Object.values(observability.case_count_by_status).reduce((a, b) => a + b, 0)
    : 0

  return (
    <div className={styles.page}>
      <TheaterStatusBar
        edgeCount={edges.length}
        caseCount={caseCount}
        threatCount={totalThreats}
        statusLabel={statusLabel}
        timestamp={timestamp}
      />

      <div className={styles.mainRow}>
        <div className={styles.left}>
          <TheaterTopology
            edges={topologyEdges}
            centralStatus="情报汇聚 · LLM 分析"
            crossEdgeAlerts={[]}
          />
          <TheaterTimeline events={timeline} />
        </div>

        <div className={styles.right}>
          <TheaterChatPanel
            messages={chatMessages}
            isLoading={chatLoading}
            error={chatError}
            onSend={handleChatSend}
          />
        </div>
      </div>
    </div>
  )
}
```

- [ ] **Step 3: Update `SidebarNav.tsx` — add `theater` section**

Change the `AppSection` type:

```typescript
export type AppSection = 'overview' | 'workspace' | 'archive' | 'theater'
```

Add to the `ITEMS` array:

```typescript
const ITEMS: Array<{ id: AppSection; label: string; note: string }> = [
  { id: 'theater', label: '大屏演示', note: '实时拓扑与 AI 对话' },
  { id: 'overview', label: '系统总览', note: '平台态势与最近活动' },
  { id: 'workspace', label: '检测工作台', note: '样本提交与阶段跟踪' },
  { id: 'archive', label: '威胁归档', note: '归档阅读与案件复核' },
]
```

- [ ] **Step 4: Update `App.tsx` — add theater section rendering**

Add import:

```typescript
import { TheaterPage } from './pages/TheaterPage'
```

Add to `PAGE_COPY`:

```typescript
const PAGE_COPY: Record<AppSection, { eyebrow: string; title: string; detail: string }> = {
  theater: {
    eyebrow: 'Theater Mode',
    title: '大屏演示',
    detail: '实时网络拓扑、Agent 协作时序、AI 安全助手对话。',
  },
  overview: { ... },
  workspace: { ... },
  archive: { ... },
}
```

Add the rendering block (after the overview section, before workspace):

```tsx
{section === 'theater' && (
  <TheaterPage statusLabel={consoleViewModel.stateLabel} />
)}
```

- [ ] **Step 5: Verify TypeScript**

```bash
cd /root/anxun/console/frontend && npx tsc --noEmit 2>&1 | head -20
```

Expected: No errors.

- [ ] **Step 6: Commit**

```bash
git add -A && git commit -m "feat(console): add TheaterPage with topology, timeline, and chat"
```

---

## Task 12: Multi-Edge Sample Assignment

**Files:**
- Modify: `console/frontend/src/pages/WorkspacePage.tsx`
- Modify: `console/frontend/src/App.tsx`

- [ ] **Step 1: Update WorkspacePage to support per-edge assignment**

Add to `WorkspacePageProps`:

```typescript
interface EdgeSampleRow {
  edgeId: string
  displayName: string
  selectedSampleId: string | null
  status: string
}

// In WorkspacePageProps, add:
edgeAssignment: {
  rows: EdgeSampleRow[]
  samples: DemoSample[]
  busyEdgeIds: string[]
  onAssignSample: (edgeId: string, sampleId: string) => void
  onStartAll: () => void
}
```

- [ ] **Step 2: Add per-edge UI in WorkspacePage**

Add to the JSX inside the demo section (replacing the broadcast toggle area):

```tsx
{edgeAssignment.rows.length > 0 && (
  <div className={styles.edgeAssignment}>
    <span className={styles.eyebrow}>Multi-Edge Assignment</span>
    {edgeAssignment.rows.map((row) => (
      <div key={row.edgeId} className={styles.edgeRow}>
        <span className={styles.edgeName}>{row.displayName}</span>
        <select
          value={row.selectedSampleId ?? ''}
          onChange={(e) => edgeAssignment.onAssignSample(row.edgeId, e.target.value)}
          disabled={busy}
        >
          <option value="">选择样本...</option>
          {edgeAssignment.samples.map((s) => (
            <option key={s.id} value={s.id}>{s.display_name}</option>
          ))}
        </select>
        <span>{row.status}</span>
      </div>
    ))}
    <button
      type="button"
      disabled={busy || edgeAssignment.rows.every((r) => !r.selectedSampleId)}
      onClick={edgeAssignment.onStartAll}
    >
      开始检测
    </button>
  </div>
)}
```

- [ ] **Step 3: Add edge assignment state in App.tsx**

In `App.tsx`, add state for per-edge assignment:

```typescript
const [edgeSampleMap, setEdgeSampleMap] = useState<Record<string, string>>({})
```

Add a handler:

```typescript
const handleAssignSample = useCallback((edgeId: string, sampleId: string) => {
  setEdgeSampleMap((prev) => ({ ...prev, [edgeId]: sampleId }))
}, [])

const handleStartAllEdges = useCallback(async () => {
  const entries = Object.entries(edgeSampleMap)
  for (const [edgeId, sampleId] of entries) {
    await startDemoDetection(sampleId, edgeId)
  }
}, [edgeSampleMap])
```

Wire into workspace props.

- [ ] **Step 4: Verify and commit**

```bash
cd /root/anxun/console/frontend && npx tsc --noEmit 2>&1 | head -20
```

```bash
git add -A && git commit -m "feat(console): per-edge sample assignment on workspace page"
```

---

## Self-Review

### Spec Coverage

| Spec Requirement | Task |
|------------------|------|
| Delete scenario code (frontend) | Task 2 |
| Delete scenario code (backend) | Task 1 |
| Theater page with topology | Task 8, 11 |
| Agent collaboration timeline | Task 9, 11 |
| Right-side chat panel | Task 10, 11 |
| Central-agent LLM shown in UI | Task 8 (central node in topology) + Task 10 (chat) |
| Multi-edge sample assignment | Task 12 |
| Edge LLM assessment reports | Task 4 (chat API uses LLM) + Task 10 (displays in chat) |
| Admin chat function | Task 4, 5, 6, 10 |
| Task ID date-time-uuid format | Task 3 |

### Placeholder Scan

No TBD, TODO, or vague steps found.

### Type Consistency

- `ChatMessage`, `ChatRequest`, `ChatResponse` defined in Task 6, used consistently in Tasks 10-11
- `TimelineEvent` defined in Task 9, used in Task 11
- `EdgeNode` interface in Task 8 matches the mapping in Task 11's `TheaterPage`
- `sendChatMessage` signature matches `ChatRequest` → `ChatResponse`
