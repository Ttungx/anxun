# Phase 2 WP-11 Console Multi-Edge Control Plane Enhancement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `console` from basic visibility to a practical multi-edge control plane with edge-aware browsing, scoped manual network analysis, cross-edge case context, and resilient list/detail behavior.

**Architecture:** Keep `console` as the single operator entry point. Extend the backend proxy just enough to forward optional network-analysis scope, add typed multi-edge response models in the frontend, then evolve the existing `App` and `CaseReviewPanel` UI so operators can filter cases by edge, trigger scoped analysis without losing context, and keep list views usable while details reload or fail.

**Tech Stack:** FastAPI backend proxy, Python `unittest`, React 18, TypeScript, Vitest, existing console frontend component structure

---

### Task 1: Add a scoped multi-edge network-analysis contract to the console backend and frontend API client

**Files:**
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/types/api.ts`
- Test: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Add the failing backend tests for scoped network analysis**

```python
# console/backend/tests/test_control_plane.py

def test_post_network_analyze_forwards_selected_edge_ids(self):
    async def run_test():
        payload = {
            "analysis_id": "network-analysis-501",
            "generated_at": "2026-04-14T11:00:00Z",
            "summary": {
                "edge_count": 1,
                "edges_with_alerts": 1,
                "total_threats": 2,
                "highest_risk_edge": "edge2",
                "recommended_action": "Review edge2 first",
            },
            "edges": [
                {
                    "edge_id": "edge2",
                    "display_name": "Edge 2",
                    "threat_count": 2,
                    "risk_level": "high",
                    "generated_at": "2026-04-14T10:58:00Z",
                }
            ],
        }

        with patch.object(main.central_agent_client, "analyze_network", return_value=payload) as mocked:
            response = await main.analyze_network(main.NetworkAnalyzeBody(edge_ids=["edge2"]))

        mocked.assert_called_once_with(edge_ids=["edge2"])
        self.assertEqual(response["edges"][0]["edge_id"], "edge2")

    import asyncio

    asyncio.run(run_test())
```

- [ ] **Step 2: Add the failing frontend request and type updates**

```ts
// console/frontend/src/types/api.ts
export interface CorrelationSignal {
  signal_type: string
  signal_key: string
  signal_value: string
  edge_ids: string[]
  event_ids: string[]
  source_paths: string[]
}

export interface CorrelationSummary {
  case_id: string
  event_count: number
  edge_count: number
  edge_ids: string[]
  label_counts: Record<string, number>
  cross_edge_signal_count: number
  cross_edge_signals: CorrelationSignal[]
  time_window: {
    first_reported_at: string | null
    last_reported_at: string | null
    window_seconds: number
  }
}

export interface NetworkAnalyzeRequest {
  edge_ids?: string[]
}

export interface CaseDetail extends CaseSummary {
  correlation_summary: CorrelationSummary
  events: Array<Record<string, unknown>>
  timeline: Array<Record<string, unknown>>
  review: CaseReviewDecision
}


// console/frontend/src/api/client.ts
export async function startNetworkAnalysis(request: NetworkAnalyzeRequest = {}): Promise<NetworkAnalysisResult> {
  const response = await fetch(`${API_BASE}/network/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })
  ...
}
```

- [ ] **Step 3: Run the backend test first**

Run: `rtk python3 -m unittest console.backend.tests.test_control_plane -v`
Expected: FAIL because the backend route currently accepts no request body and does not forward `edge_ids`.

- [ ] **Step 4: Implement the scoped network-analysis request path**

```python
# console/backend/app/main.py
class NetworkAnalyzeBody(BaseModel):
    edge_ids: list[str] = Field(default_factory=list)


@app.post("/api/network/analyze")
async def analyze_network(request: NetworkAnalyzeBody) -> Dict[str, Any]:
    return central_agent_client.analyze_network(edge_ids=request.edge_ids or None)


# console/backend/app/central_client.py

def analyze_network(self, *, edge_ids: List[str] | None = None) -> Dict[str, Any]:
    payload = {"edge_ids": edge_ids} if edge_ids else None
    analysis = self._post("/api/v1/network/analyze", payload=payload)
    ...
```

- [ ] **Step 5: Re-run the backend suite**

Run: `rtk python3 -m unittest console.backend.tests.test_control_plane -v`
Expected: PASS, including the new request-forwarding test.

- [ ] **Step 6: Commit the control-plane contract slice**

```bash
rtk git add console/backend/tests/test_control_plane.py console/backend/app/main.py console/backend/app/central_client.py console/frontend/src/api/client.ts console/frontend/src/types/api.ts
rtk git commit -m "feat(wp11): add scoped network analysis contract"
```

### Task 2: Add edge-aware case browsing and scoped analysis controls to the frontend

**Files:**
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/components/CaseReviewPanel.tsx`
- Modify: `console/frontend/src/App.test.tsx`
- Modify: `console/frontend/src/types/api.ts`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing frontend interaction test**

```tsx
// console/frontend/src/App.test.tsx
it('filters cases by edge and starts scoped network analysis without losing selection', async () => {
  vi.mocked(client.getCases).mockResolvedValue([
    {
      case_id: 'case-001',
      primary_event_id: 'event-001',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge1'],
      opened_at: '2026-04-14T10:00:00Z',
      updated_at: '2026-04-14T10:05:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
    },
    {
      case_id: 'case-002',
      primary_event_id: 'event-002',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge2', 'edge3'],
      opened_at: '2026-04-14T10:01:00Z',
      updated_at: '2026-04-14T10:06:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
    },
  ])
  vi.mocked(client.getCase).mockResolvedValue({
    case_id: 'case-002',
    primary_event_id: 'event-002',
    status: 'investigating',
    priority: 'high',
    edge_ids: ['edge2', 'edge3'],
    opened_at: '2026-04-14T10:01:00Z',
    updated_at: '2026-04-14T10:06:00Z',
    final_label: null,
    final_confidence: null,
    resolution_reason: null,
    correlation_summary: {
      case_id: 'case-002',
      event_count: 2,
      edge_count: 2,
      edge_ids: ['edge2', 'edge3'],
      label_counts: { Botnet: 2 },
      cross_edge_signal_count: 1,
      cross_edge_signals: [
        {
          signal_type: 'shared_ioc',
          signal_key: 'ioc',
          signal_value: 'dns:bad.example',
          edge_ids: ['edge2', 'edge3'],
          event_ids: ['event-002', 'event-003'],
          source_paths: ['event.lightweight_evidence.iocs[]'],
        },
      ],
      time_window: {
        first_reported_at: '2026-04-14T10:01:00Z',
        last_reported_at: '2026-04-14T10:03:00Z',
        window_seconds: 120,
      },
    },
    events: [],
    timeline: [],
    review: { decision: 'request_more_context', review_scope: 'cross_edge', signal_count: 1 },
  })
  vi.mocked(client.startNetworkAnalysis).mockResolvedValue({
    analysis_id: 'network-analysis-502',
    generated_at: '2026-04-14T11:00:00Z',
    summary: {
      edge_count: 1,
      edges_with_alerts: 1,
      total_threats: 2,
      highest_risk_edge: 'edge2',
      recommended_action: 'Review edge2 first',
    },
    edges: [
      {
        edge_id: 'edge2',
        display_name: 'Edge 2',
        threat_count: 2,
        risk_level: 'high',
        generated_at: '2026-04-14T10:58:00Z',
      },
    ],
  })

  render(<App />)

  expect(await screen.findByRole('button', { name: /case-001/i })).toBeInTheDocument()
  fireEvent.click(await screen.findByRole('button', { name: '按 edge2 筛选案件' }))
  expect(screen.queryByRole('button', { name: /case-001/i })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /case-002/i })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: '仅分析当前 edge' }))
  fireEvent.click(screen.getByRole('button', { name: '触发网络研判' }))

  await waitFor(() => {
    expect(client.startNetworkAnalysis).toHaveBeenCalledWith({ edge_ids: ['edge2'] })
  })
  expect(screen.getByText(/dns:bad\.example/)).toBeInTheDocument()
})
```

- [ ] **Step 2: Run the frontend test and confirm it fails first**

Run: `rtk npm --prefix console/frontend test -- src/App.test.tsx`
Expected: FAIL because the UI does not yet expose edge-aware case filters, scoped analysis mode, or typed correlation highlights.

- [ ] **Step 3: Add edge-aware case filters and scoped analysis controls**

```tsx
// console/frontend/src/App.tsx
const [caseEdgeFilter, setCaseEdgeFilter] = useState<string>('all')
const [networkScope, setNetworkScope] = useState<'all' | 'selected'>('all')

const visibleCases = cases.filter((caseItem) => {
  if (caseEdgeFilter === 'all') return true
  return caseItem.edge_ids.includes(caseEdgeFilter)
})

const handleNetworkAnalyze = useCallback(async () => {
  setNetworkAnalyzeBusy(true)
  setNetworkAnalysisError(null)
  try {
    const edgeIds = networkScope === 'selected' && selectedEdgeId ? [selectedEdgeId] : undefined
    const analysis = await startNetworkAnalysis(edgeIds ? { edge_ids: edgeIds } : {})
    setNetworkAnalysis(analysis)
  } catch (analysisError) {
    setNetworkAnalysisError(analysisError instanceof Error ? analysisError.message : 'Network analysis failed')
  } finally {
    setNetworkAnalyzeBusy(false)
  }
}, [networkScope, selectedEdgeId])
```

```tsx
// console/frontend/src/components/CaseReviewPanel.tsx
export function CaseReviewPanel({
  cases,
  selectedCaseId,
  selectedCase,
  corrections,
  listLoading,
  detailLoading,
  listError,
  detailError,
  reviewBusy,
  onSelectCase,
  onRefreshReview,
  caseEdgeFilter,
  availableEdgeIds,
  onCaseEdgeFilterChange,
}: CaseReviewPanelProps) {
  const visibleCases = cases.filter((caseItem) => {
    if (caseEdgeFilter === 'all') return true
    return caseItem.edge_ids.includes(caseEdgeFilter)
  })

  return (
    <section aria-label="case review panel">
      <div>
        <button type="button" onClick={() => onCaseEdgeFilterChange('all')}>全部案件</button>
        {availableEdgeIds.map((edgeId) => (
          <button key={edgeId} type="button" onClick={() => onCaseEdgeFilterChange(edgeId)}>
            {`按 ${edgeId} 筛选案件`}
          </button>
        ))}
      </div>
      <div>
        {visibleCases.map((caseItem) => (
          <button key={caseItem.case_id} type="button" onClick={() => onSelectCase(caseItem.case_id)}>
            <strong>{caseItem.case_id}</strong>
            <span>{caseItem.edge_ids.join(', ')}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
```

- [ ] **Step 4: Re-run the frontend test suite**

Run: `rtk npm --prefix console/frontend test -- src/App.test.tsx`
Expected: PASS, including the new case-filtering and scoped-network-analysis interaction test.

- [ ] **Step 5: Commit the multi-edge browsing slice**

```bash
rtk git add console/frontend/src/App.tsx console/frontend/src/components/CaseReviewPanel.tsx console/frontend/src/App.test.tsx console/frontend/src/types/api.ts
rtk git commit -m "feat(wp11): add multi-edge browsing controls"
```

### Task 3: Surface cross-edge case context while preserving list usability under partial failures

**Files:**
- Modify: `console/frontend/src/components/CaseReviewPanel.tsx`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/App.test.tsx`
- Modify: `docs/references/api_specs.md`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Add the failing resilience and detail-context test**

```tsx
// console/frontend/src/App.test.tsx
it('keeps filtered case rows visible when detail refresh fails and still shows the last known correlation context', async () => {
  vi.mocked(client.getCases).mockResolvedValue([
    {
      case_id: 'case-010',
      primary_event_id: 'event-010',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge2', 'edge3'],
      opened_at: '2026-04-14T10:10:00Z',
      updated_at: '2026-04-14T10:15:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
    },
  ])
  vi.mocked(client.getCase)
    .mockResolvedValueOnce({
      case_id: 'case-010',
      primary_event_id: 'event-010',
      status: 'investigating',
      priority: 'high',
      edge_ids: ['edge2', 'edge3'],
      opened_at: '2026-04-14T10:10:00Z',
      updated_at: '2026-04-14T10:15:00Z',
      final_label: null,
      final_confidence: null,
      resolution_reason: null,
      correlation_summary: {
        case_id: 'case-010',
        event_count: 2,
        edge_count: 2,
        edge_ids: ['edge2', 'edge3'],
        label_counts: { Botnet: 2 },
        cross_edge_signal_count: 1,
        cross_edge_signals: [
          {
            signal_type: 'shared_identity',
            signal_key: 'host_id',
            signal_value: 'host_id:workstation-7',
            edge_ids: ['edge2', 'edge3'],
            event_ids: ['event-010', 'event-011'],
            source_paths: ['event.identity.host_id'],
          },
        ],
        time_window: {
          first_reported_at: '2026-04-14T10:10:00Z',
          last_reported_at: '2026-04-14T10:13:00Z',
          window_seconds: 180,
        },
      },
      events: [],
      timeline: [],
      review: { decision: 'confirm', review_scope: 'cross_edge', signal_count: 1 },
    })
    .mockRejectedValueOnce(new Error('Case detail unavailable'))

  render(<App />)

  expect(await screen.findByText('host_id:workstation-7')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: '刷新并触发复核' }))

  expect(await screen.findByText('Case detail unavailable')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /case-010/i })).toBeInTheDocument()
  expect(screen.getByText('host_id:workstation-7')).toBeInTheDocument()
})
```

- [ ] **Step 2: Run the frontend suite and confirm it fails first**

Run: `rtk npm --prefix console/frontend test -- src/App.test.tsx`
Expected: FAIL because the panel does not yet preserve the last known correlation context during a detail-refresh failure.

- [ ] **Step 3: Preserve the last known detail context and render correlation highlights**

```tsx
// console/frontend/src/App.tsx
const [selectedCaseSnapshot, setSelectedCaseSnapshot] = useState<CaseDetail | null>(null)

useEffect(() => {
  if (!selectedCaseId) {
    setSelectedCase(null)
    setSelectedCaseSnapshot(null)
    return
  }

  setCaseDetailLoading(true)
  setCaseDetailError(null)
  void getCase(selectedCaseId)
    .then((caseDetail) => {
      setSelectedCase(caseDetail)
      setSelectedCaseSnapshot(caseDetail)
    })
    .catch((caseError) => {
      setCaseDetailError(caseError instanceof Error ? caseError.message : 'Case detail unavailable')
      setSelectedCase((current) => current)
    })
    .finally(() => {
      setCaseDetailLoading(false)
    })
}, [selectedCaseId])
```

```tsx
// console/frontend/src/components/CaseReviewPanel.tsx
const caseForDisplay = selectedCase ?? selectedCaseSnapshot
const signals = caseForDisplay?.correlation_summary.cross_edge_signals ?? []

{signals.length > 0 && (
  <div>
    <p>{`跨 Edge 信号 ${signals.length}`}</p>
    {signals.slice(0, 3).map((signal) => (
      <p key={`${signal.signal_type}-${signal.signal_value}`}>
        {signal.signal_value}
      </p>
    ))}
  </div>
)}
```

- [ ] **Step 4: Update the console API doc for the new operator path**

````md
# docs/references/api_specs.md
#### POST `/api/network/analyze`

支持可选请求体：

```json
{
  "edge_ids": ["edge2"]
}
```

当请求体为空时表示全网；当传入 `edge_ids` 时表示只针对选中的 edge 范围执行手动综合研判。

`console` 前端必须：

- 支持按 `edge_id` 筛选案件列表
- 在案件详情刷新失败时继续保留案件列表
- 尽量保留上一次成功加载的 `correlation_summary` 供操作员继续阅读
````

- [ ] **Step 5: Re-run the frontend suite**

Run: `rtk npm --prefix console/frontend test -- src/App.test.tsx`
Expected: PASS, including the new resilience and correlation-highlight behavior.

- [ ] **Step 6: Commit the resilient-detail slice**

```bash
rtk git add console/frontend/src/App.tsx console/frontend/src/components/CaseReviewPanel.tsx console/frontend/src/App.test.tsx docs/references/api_specs.md
rtk git commit -m "feat(wp11): preserve multi-edge case context in console"
```

---

## Self-Review

- Spec coverage: This plan covers the full WP-11 scope: edge-aware browsing and filtering, scoped manual network-analysis entry points, multi-edge case navigation, and stable list usability during detail reload or failure.
- Placeholder scan: Removed vague implementation notes and left exact files, commands, test cases, and commit boundaries.
- Type consistency: `CorrelationSummary`, `CorrelationSignal`, `NetworkAnalyzeRequest`, and the `edge_ids` request path use the same names across backend, frontend client, UI, and tests.
