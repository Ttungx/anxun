# Competition Demo Frontend Overhaul

> 计算机设计大赛 AI 实践赛道演示前端改造设计。受众：技术评委。

## Decisions Summary

| Topic | Decision |
|-------|----------|
| Audience | Technical judges (计设 AI 实践赛道) |
| Page structure | New "Theater Mode" page + existing pages as drill-down |
| Topology style | Hybrid topology with per-node metric panels |
| Chat placement | Right-side fixed panel (1/3 width) |
| Rendering tech | React + CSS Modules + SVG (existing stack, no new heavy deps) |
| Scenario code | Delete all scenario/dry-run code |
| Task ID format | `YYYYMMDD-HHMMSS-{uuid[:8]}` |
| Chat backend | New `POST /api/v1/chat` on central-agent via ExternalLLMClient |

## 1. Delete Scenario/Dry-Run Code

Remove all "剧情演绎" related code:

**Frontend:**
- `console/frontend/src/components/ScenarioLibrary.tsx` + test + CSS
- `console/frontend/src/components/ScenarioRunPanel.tsx` + test
- `console/frontend/src/types/api.ts` — remove `Scenario*` types
- `console/frontend/src/api/client.ts` — remove `getScenarios`, `getScenario`, `startScenarioDryRun`, `getScenarioRun`
- `console/frontend/src/App.tsx` — remove scenario state, props, imports
- `console/frontend/src/pages/WorkspacePage.tsx` — remove scenario section

**Backend:**
- `console/backend/app/scenarios/` — delete entire directory
- `console/backend/app/main.py` — remove scenario imports and `/api/scenarios/*` routes

**Tests:**
- `console/backend/tests/test_scenario_dry_run.py`
- `console/backend/tests/test_scenarios_api.py`
- `console/frontend/src/components/ScenarioLibrary.test.tsx`
- `console/frontend/src/components/ScenarioRunPanel.test.tsx`

## 2. Theater Mode Page (New)

New page: `TheaterPage`. Accessible via sidebar nav as "大屏演示".

### Layout (2-column)

```
┌──────────────────────────────────────────────────────────────┐
│ Status Bar: brand · online · global metrics · timestamp      │
├──────────────────────────────────────┬───────────────────────┤
│                                      │                       │
│  Network Topology (SVG)              │  AI Chat Panel        │
│  - Central node (center)             │  - LLM reports        │
│  - Edge-1/2/3 nodes (around)        │  - Recommendations    │
│  - Per-node metric badges            │  - Admin Q&A history  │
│  - SVG lines with flow animation     │  - Input bar          │
│  - Cross-edge correlation alerts     │                       │
│                                      │                       │
├──────────────────────────────────────┤                       │
│  Agent Collaboration Timeline        │                       │
│  4 columns: E1 | E2 | E3 | Central  │                       │
│  Rows: real-time events, scrolling   │                       │
├──────────────────────────────────────┤                       │
│  Pipeline Progress | Recent Tasks    │                       │
└──────────────────────────────────────┴───────────────────────┘
```

### Components to create

- `TheaterPage.tsx` — page container
- `TheaterTopology.tsx` — SVG topology with node cards and connection lines
- `TheaterTimeline.tsx` — 4-column collaboration event stream
- `TheaterChatPanel.tsx` — chat panel with message list and input
- `TheaterStatusBar.tsx` — top status bar

### Data flow

- Poll `/api/tasks/active` + `/api/edges` + `/api/observability/summary` on interval (2s)
- Topology node status derived from edge health + active tasks
- Timeline events sourced from task progress updates + case timeline API
- Chat calls new `/api/v1/chat` endpoint

## 3. Multi-Edge Sample Assignment

Modify WorkspacePage to support per-edge sample selection.

### Layout addition

In the demo sample section of WorkspacePage, replace single broadcast toggle with a per-edge assignment row:

```
Edge-1: [sample dropdown]  [status badge]
Edge-2: [sample dropdown]  [status badge]
Edge-3: [sample dropdown]  [status badge]
         [开始检测 button]
```

Keep existing broadcast mode as a quick action: "一键全发同一样本".

### Backend changes

- Existing `POST /api/detect-demo` already accepts `edge_id` — call it once per assigned edge.
- New frontend orchestration: fire multiple requests in parallel, track each task independently.

## 4. Chat API (Central-Agent)

New endpoint on central-agent:

```
POST /api/v1/chat
Body: { "message": string, "scope": "network" | "edge", "edge_id"?: string }
Response: { "message_id": string, "reply": string, "analysis": {...}, "timestamp": string }
```

Implementation: wraps `ExternalLLMClient.analyze()` with a conversation context. Stores recent messages in memory (no persistence needed for demo). The intel_bundle is built from current edge reports and case data in the store.

Frontend: `TheaterChatPanel` calls this via console backend proxy (`/api/chat` → central-agent `/api/v1/chat`).

## 5. Task Archival Format

Change task ID generation to `YYYYMMDD-HHMMSS-{uuid[:8]}`.

- Location: `console/backend/app/main.py` — `start_demo_detection()` and `upload_pcap()` functions where `uuid4()` is called
- Replace `str(uuid4())` with formatted ID

## 6. Files Changed (Summary)

**New files:**
- `console/frontend/src/pages/TheaterPage.tsx`
- `console/frontend/src/pages/TheaterPage.module.css`
- `console/frontend/src/components/theater/TheaterTopology.tsx`
- `console/frontend/src/components/theater/TheaterTimeline.tsx`
- `console/frontend/src/components/theater/TheaterChatPanel.tsx`
- `console/frontend/src/components/theater/TheaterStatusBar.tsx`
- Tests for each

**Modified files:**
- `console/frontend/src/App.tsx` — add TheaterPage section, remove scenario code
- `console/frontend/src/App.module.css` — minor adjustments
- `console/frontend/src/components/SidebarNav.tsx` — add "大屏演示" nav item
- `console/frontend/src/pages/WorkspacePage.tsx` — per-edge sample assignment, remove scenario
- `console/frontend/src/api/client.ts` — add chat API, remove scenario APIs
- `console/frontend/src/types/api.ts` — add chat types, remove scenario types
- `console/backend/app/main.py` — remove scenario routes, add chat proxy, task ID format
- `central-agent/app/main.py` — add `POST /api/v1/chat` endpoint

**Deleted files:**
- `console/backend/app/scenarios/` (entire directory)
- `console/frontend/src/components/ScenarioLibrary.*`
- `console/frontend/src/components/ScenarioRunPanel.*`
- Related test files

## Constraints

- Do NOT restructure existing page architecture — TheaterPage is additive
- Existing OverviewPage, WorkspacePage, ArchivePage stay as-is (minus scenario removal)
- Topology uses pure SVG + CSS, no new heavy libraries
- Chat endpoint is demo-scoped, no persistence required
