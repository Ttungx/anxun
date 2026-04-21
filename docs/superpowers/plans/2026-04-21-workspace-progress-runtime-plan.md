# Workspace Progress Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the workspace progress surface into a stage-first workflow panel with honest multi-edge node progress, and fix `deep_analysis` heartbeat gaps so slow runs no longer look frozen.

**Architecture:** Keep the existing `App -> WorkspacePage` data flow, but replace the workspace-only `ProgressBoard + StageDetailBoard` pair with a dedicated `WorkflowProgressPanel` composed of focused stage-card and node-lane helpers. On the backend, isolate deep-analysis progress math in a helper and call it before and after each classified window so `console/backend` keeps receiving fresh `stage_counters` and `last_progress_at` snapshots.

**Tech Stack:** React 18, TypeScript, Vitest, Testing Library, CSS Modules, FastAPI, Pydantic, pytest/unittest, existing polling-based runtime APIs

---

## File Structure

- Create: `edge-agent/app/deep_analysis_progress.py`
  Purpose: Build consistent `deep_analysis` snapshot payloads (`overall_progress`, `stage_progress`, `stage_counters`, queue metadata) from scheduler state.
- Create: `edge-agent/tests/test_deep_analysis_progress.py`
  Purpose: Unit-test deep-analysis progress math without booting the full pipeline.
- Modify: `edge-agent/app/main.py`
  Purpose: Wire the helper into the runtime loop and refresh progress after each completed classification.
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
  Purpose: Add integration-style regression coverage proving `deep_analysis` emits multiple progress updates instead of a single stale snapshot.
- Create: `console/frontend/src/components/workflow-progress/workflowProgress.ts`
  Purpose: Derive stage cards, node cards, and progress health (`active`, `slow`, `stalled`) from existing runtime fields.
- Create: `console/frontend/src/components/workflow-progress/workflowProgress.test.ts`
  Purpose: Unit-test multi-edge degradation, central-agent state mapping, and stalled-vs-slow logic.
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.tsx`
  Purpose: Render the new workspace workflow panel.
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.module.css`
  Purpose: Workspace-only styles for the stage flow and node lane.
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.test.tsx`
  Purpose: Component coverage for the rendered workflow cards and node lane.
- Modify: `console/frontend/src/pages/WorkspacePage.tsx`
  Purpose: Replace `ProgressBoard` and `StageDetailBoard` with the new panel.
- Modify: `console/frontend/src/pages/WorkspacePage.module.css`
  Purpose: Adjust stage-area layout so the new panel owns the visual weight.
- Modify: `console/frontend/src/App.tsx`
  Purpose: Assemble runtime props for the new panel, including multi-edge target IDs and central-agent state inputs.
- Modify: `console/frontend/src/App.test.tsx`
  Purpose: End-to-end UI regression coverage for stalled heartbeats, multi-edge cluster rendering, and recovered task state.

### Task 1: Extract Deep-Analysis Progress Math

**Files:**
- Create: `edge-agent/app/deep_analysis_progress.py`
- Test: `edge-agent/tests/test_deep_analysis_progress.py`

- [ ] **Step 1: Write the failing test**

```python
from app.deep_analysis_progress import build_deep_analysis_snapshot
from app.deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow


def test_build_deep_analysis_snapshot_includes_completed_and_queue_counters():
    scheduler = DeepAnalysisScheduler(max_inflight=2, promotion_confidence=0.85)
    scheduler.enqueue(
        ScheduledWindow(window_id="queued-1", flow_key=("1.1.1.1", 1, "2.2.2.2", 2, "TCP"), svm_confidence=0.99)
    )
    scheduler.enqueue(
        ScheduledWindow(window_id="queued-2", flow_key=("1.1.1.1", 3, "2.2.2.2", 4, "TCP"), svm_confidence=0.99)
    )
    scheduler.start_available()

    snapshot = build_deep_analysis_snapshot(
        completed_count=4,
        total_windows=10,
        scheduler=scheduler,
        replay_cursor={"packets_ingested": 2048, "total_packets": 4096},
        active_window_count=3,
    )

    assert snapshot["overall_progress"] == 75
    assert snapshot["stage_progress"] == 40
    assert snapshot["counters"] == {
        "completed": 4,
        "queued": 0,
        "inflight": 2,
        "total_windows": 10,
        "pending_promotion": 0,
    }
    assert snapshot["queue_depth"] == 2
    assert snapshot["message"] == "深度分析处理中"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk python -m pytest edge-agent/tests/test_deep_analysis_progress.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.deep_analysis_progress'`

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from typing import Any, Dict

from .deep_analysis_scheduler import DeepAnalysisScheduler


def build_deep_analysis_snapshot(
    *,
    completed_count: int,
    total_windows: int,
    scheduler: DeepAnalysisScheduler,
    replay_cursor: Dict[str, Any],
    active_window_count: int,
) -> Dict[str, Any]:
    bounded_total = max(total_windows, 1)
    stage_progress = int((completed_count / bounded_total) * 100)
    overall_progress = 65 + int((completed_count / bounded_total) * 25)

    return {
        "overall_progress": min(overall_progress, 90),
        "stage_progress": min(stage_progress, 100),
        "counters": {
            "completed": completed_count,
            "queued": scheduler.queued_count,
            "inflight": scheduler.inflight_count,
            "total_windows": bounded_total,
            "pending_promotion": scheduler.pending_promotion_count,
        },
        "message": "深度分析处理中",
        "replay_cursor": dict(replay_cursor),
        "active_window_count": active_window_count,
        "queue_depth": scheduler.queued_count + scheduler.inflight_count,
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `rtk python -m pytest edge-agent/tests/test_deep_analysis_progress.py -q`
Expected: PASS with `1 passed`

- [ ] **Step 5: Commit**

```bash
rtk git add edge-agent/app/deep_analysis_progress.py edge-agent/tests/test_deep_analysis_progress.py
rtk git commit -m "test: cover deep-analysis progress snapshots"
```

### Task 2: Refresh Heartbeats During Deep Analysis

**Files:**
- Modify: `edge-agent/app/main.py`
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
- Test: `edge-agent/tests/test_deep_analysis_progress.py`

- [ ] **Step 1: Write the failing regression test**

```python
    async def test_pipeline_refreshes_deep_analysis_progress_after_each_completed_window(self):
        task = main.Task(task_id="task-deep-analysis-heartbeat", pcap_path="/tmp/fake.pcap", pcap_size=512)
        main.tasks[task.task_id] = task

        flow_one = SimpleNamespace(
            src="10.0.0.1",
            sport=1111,
            dst="10.0.0.2",
            dport=443,
            proto="TCP",
            packet_count=5,
            total_bytes=2500,
            start_time=1.0,
            end_time=1.5,
        )
        flow_two = SimpleNamespace(
            src="10.0.0.3",
            sport=2222,
            dst="10.0.0.4",
            dport=8443,
            proto="TCP",
            packet_count=6,
            total_bytes=3600,
            start_time=2.0,
            end_time=2.5,
        )
        flow_processor = SimpleNamespace(
            process_pcap=lambda _: ([flow_one, flow_two], {"total_packets": 11}),
            extract_statistical_features=lambda _: {"feature": 1},
            flow_to_text=lambda flow: f"flow text {flow.sport}",
        )
        tokenizer = SimpleNamespace(
            tokenize_flow=lambda **_: ("prompt", 12, False),
            parse_llm_response=lambda _: {"final_label": "Botnet", "secondary_label": "C2", "llm_confidence": 0.93},
        )
        model_client = SimpleNamespace(classify=AsyncMock(side_effect=["Botnet", "Botnet"]))

        deep_updates = []
        real_update = main.update_task_progress

        def spying_update(task_obj, **kwargs):
            if kwargs["stage"] == main.TaskStage.DEEP_ANALYSIS:
                deep_updates.append(dict(kwargs["counters"]))
            return real_update(task_obj, **kwargs)

        with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
            main, "TrafficTokenizer", return_value=tokenizer
        ), patch.object(main, "call_svm_service", AsyncMock(return_value={"prediction": 1, "confidence": 0.91})), patch.object(
            main, "build_classification_model_client", return_value=model_client
        ), patch.object(main, "update_task_progress", side_effect=spying_update):
            await main.run_detection_pipeline(task.task_id)

        self.assertGreaterEqual(len(deep_updates), 3)
        self.assertEqual(deep_updates[0]["completed"], 0)
        self.assertEqual(deep_updates[-1]["completed"], 2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk python -m pytest edge-agent/tests/test_pipeline_reporting.py -q`
Expected: FAIL because `deep_updates[-1]["completed"]` remains `0` or only one deep-analysis snapshot is emitted

- [ ] **Step 3: Write minimal implementation**

```python
from .deep_analysis_progress import build_deep_analysis_snapshot

        while scheduler.queued_count or scheduler.inflight_count:
            snapshot = build_deep_analysis_snapshot(
                completed_count=len(threats),
                total_windows=total_windows,
                scheduler=scheduler,
                replay_cursor=task.replay_cursor,
                active_window_count=window_manager.snapshot_counts()["active_windows"],
            )
            update_task_progress(
                task,
                stage=TaskStage.DEEP_ANALYSIS,
                overall_progress=snapshot["overall_progress"],
                stage_progress=snapshot["stage_progress"],
                counters=snapshot["counters"],
                message=snapshot["message"],
                replay_cursor=snapshot["replay_cursor"],
                active_window_count=snapshot["active_window_count"],
                queue_depth=snapshot["queue_depth"],
            )

            for scheduled in scheduler.start_available():
                flow_text = "\n".join(segment for segment in scheduled.payload_preview if segment)
                prompt, token_count, was_truncated = tokenizer.tokenize_flow(
                    flow_text=flow_text,
                    five_tuple=five_tuple_to_dict(scheduled.flow_key),
                )
                content = await model_client.classify(
                    system_prompt="You are a network traffic classifier. Return JSON only.",
                    user_prompt=prompt,
                    adapter_name=CLASSIFICATION_ADAPTER_NAME,
                    max_tokens=96,
                )
                classification = tokenizer.parse_llm_response(content)
                threat = {
                    "id": f"threat-{len(threats) + 1:03d}",
                    "five_tuple": five_tuple_to_dict(scheduled.flow_key),
                    "classification": {
                        "primary_label": classification.get("final_label", "Unknown"),
                        "secondary_label": classification.get("secondary_label"),
                        "confidence": classification.get("llm_confidence", scheduled.svm_confidence),
                        "model": CLASSIFICATION_ADAPTER_NAME or CLASSIFICATION_MODEL_NAME,
                    },
                    "token_info": {
                        "token_count": token_count,
                        "truncated": was_truncated,
                    },
                }
                threats.append(threat)
                scheduler.mark_done(scheduled.window_id)

                completed_snapshot = build_deep_analysis_snapshot(
                    completed_count=len(threats),
                    total_windows=total_windows,
                    scheduler=scheduler,
                    replay_cursor=task.replay_cursor,
                    active_window_count=window_manager.snapshot_counts()["active_windows"],
                )
                update_task_progress(
                    task,
                    stage=TaskStage.DEEP_ANALYSIS,
                    overall_progress=completed_snapshot["overall_progress"],
                    stage_progress=completed_snapshot["stage_progress"],
                    counters=completed_snapshot["counters"],
                    message=completed_snapshot["message"],
                    replay_cursor=completed_snapshot["replay_cursor"],
                    active_window_count=completed_snapshot["active_window_count"],
                    queue_depth=completed_snapshot["queue_depth"],
                )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `rtk python -m pytest edge-agent/tests/test_deep_analysis_progress.py edge-agent/tests/test_pipeline_reporting.py -q`
Expected: PASS with the new regression included and no existing reporting failures

- [ ] **Step 5: Commit**

```bash
rtk git add edge-agent/app/main.py edge-agent/tests/test_pipeline_reporting.py
rtk git commit -m "fix: refresh deep-analysis heartbeat during classification"
```

### Task 3: Add Frontend Progress Derivation Helpers

**Files:**
- Create: `console/frontend/src/components/workflow-progress/workflowProgress.ts`
- Create: `console/frontend/src/components/workflow-progress/workflowProgress.test.ts`
- Modify: `console/frontend/src/types/api.ts`

- [ ] **Step 1: Write the failing helper tests**

```ts
import { describe, expect, it } from 'vitest'
import {
  buildCentralAgentState,
  buildEdgeNodeCards,
  deriveProgressHealth,
  summarizeStageCounters,
} from './workflowProgress'

describe('workflowProgress', () => {
  it('keeps only the live edge on a real progress bar in multi-edge mode', () => {
    const cards = buildEdgeNodeCards({
      targetEdgeIds: ['edge1', 'edge2', 'edge3'],
      liveEdgeId: 'edge2',
      overallProgress: 76,
      stageProgress: 45,
      stageLabel: '深度分析',
      taskStatus: 'active',
    })

    expect(cards[0]).toMatchObject({ kind: 'cluster', total: 3, liveCount: 1 })
    expect(cards[2]).toMatchObject({ edgeId: 'edge2', progress: 45, progressMode: 'live' })
    expect(cards[1]).toMatchObject({ edgeId: 'edge1', progressMode: 'status-only' })
  })

  it('treats a fresh heartbeat as slow-but-alive instead of stalled', () => {
    expect(
      deriveProgressHealth({
        taskStatus: 'active',
        lastProgressAt: '2026-04-21T10:00:00.000Z',
        now: '2026-04-21T10:00:18.000Z',
        heartbeatGraceMs: 30_000,
      }),
    ).toBe('slow')
  })

  it('marks missing heartbeats as stalled after the threshold', () => {
    expect(
      deriveProgressHealth({
        taskStatus: 'active',
        lastProgressAt: '2026-04-21T10:00:00.000Z',
        now: '2026-04-21T10:01:10.000Z',
        heartbeatGraceMs: 30_000,
      }),
    ).toBe('stalled')
  })

  it('maps central reporting metadata to a central-agent label', () => {
    expect(buildCentralAgentState({ stage: 'archive_report', centralReporting: null })).toMatchObject({
      label: '归档中',
      tone: 'active',
    })
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk npm --prefix console/frontend test -- src/components/workflow-progress/workflowProgress.test.ts`
Expected: FAIL because `workflowProgress.ts` does not exist

- [ ] **Step 3: Write minimal implementation**

```ts
import type { CentralReportingMeta, PipelineStage } from '../../types/api'

export type ProgressHealth = 'active' | 'slow' | 'stalled' | 'failed'

export function deriveProgressHealth(input: {
  taskStatus: string
  lastProgressAt?: string | null
  now: string
  heartbeatGraceMs?: number
}): ProgressHealth {
  if (input.taskStatus === 'failed') return 'failed'
  if (!input.lastProgressAt) return 'slow'

  const threshold = input.heartbeatGraceMs ?? 30_000
  const ageMs = Date.parse(input.now) - Date.parse(input.lastProgressAt)
  return ageMs > threshold ? 'stalled' : 'slow'
}

export function buildEdgeNodeCards(input: {
  targetEdgeIds: string[]
  liveEdgeId: string | null
  overallProgress: number
  stageProgress: number
  stageLabel: string
  taskStatus: string
}) {
  const cluster = {
    kind: 'cluster' as const,
    total: input.targetEdgeIds.length,
    liveCount: input.liveEdgeId ? 1 : 0,
  }

  const edges = input.targetEdgeIds.map((edgeId) => ({
    kind: 'edge' as const,
    edgeId,
    label: input.stageLabel,
    progress: edgeId === input.liveEdgeId ? input.stageProgress : null,
    progressMode: edgeId === input.liveEdgeId ? 'live' as const : 'status-only' as const,
    status: edgeId === input.liveEdgeId ? input.taskStatus : 'pending',
  }))

  return [cluster, ...edges]
}

export function buildCentralAgentState(input: {
  stage: PipelineStage
  centralReporting: CentralReportingMeta | null
}) {
  if (input.centralReporting?.error || input.centralReporting?.status === 'failed') {
    return { label: '失败', tone: 'failed' as const }
  }
  if (input.stage === 'archive_report') {
    return { label: '归档中', tone: 'active' as const }
  }
  if (input.centralReporting?.status === 'uploaded') {
    return { label: '完成', tone: 'done' as const }
  }
  return { label: '等待接收', tone: 'queued' as const }
}

export function summarizeStageCounters(stageCounters: Record<string, number>): string[] {
  const completed = stageCounters.completed ?? stageCounters.processed ?? stageCounters.windows_completed
  const total = stageCounters.total ?? stageCounters.total_windows ?? stageCounters.total_packets
  const lines: string[] = []
  if (typeof completed === 'number' && typeof total === 'number' && total > 0) {
    lines.push(`${completed} / ${total}`)
  }
  if ('queued' in stageCounters || 'inflight' in stageCounters) {
    lines.push(`${stageCounters.queued ?? 0} queued / ${stageCounters.inflight ?? 0} inflight`)
  }
  return lines
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `rtk npm --prefix console/frontend test -- src/components/workflow-progress/workflowProgress.test.ts`
Expected: PASS with `4 passed`

- [ ] **Step 5: Commit**

```bash
rtk git add console/frontend/src/components/workflow-progress/workflowProgress.ts console/frontend/src/components/workflow-progress/workflowProgress.test.ts console/frontend/src/types/api.ts
rtk git commit -m "test: cover workspace progress derivation helpers"
```

### Task 4: Build and Integrate the Workflow Progress Panel

**Files:**
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.tsx`
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.module.css`
- Create: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.test.tsx`
- Modify: `console/frontend/src/pages/WorkspacePage.tsx`
- Modify: `console/frontend/src/pages/WorkspacePage.module.css`
- Modify: `console/frontend/src/App.tsx`

- [ ] **Step 1: Write the failing component test**

```tsx
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { WorkflowProgressPanel } from './WorkflowProgressPanel'

describe('WorkflowProgressPanel', () => {
  it('renders stage cards and a multi-edge node lane with only one live progress bar', () => {
    render(
      <WorkflowProgressPanel
        summaryCards={[
          { label: '任务状态', value: '分析中' },
          { label: '当前阶段', value: '深度分析' },
          { label: '当前样本', value: 'tinba.pcap' },
          { label: '总体进度', value: '76%' },
        ]}
        stageCards={[
          { id: 'packet_intake', label: '报文接入', status: 'done', progress: 100, metrics: ['4096 / 4096'] },
          { id: 'deep_analysis', label: '深度分析', status: 'active', progress: 45, metrics: ['124 / 270', '146 queued / 0 inflight'], detail: '对可疑窗口执行语义分析与标签判定。' },
        ]}
        nodeCards={[
          { kind: 'cluster', label: 'edge cluster', meta: '3 个 edge 目标 / 1 个 live edge' },
          { kind: 'edge', label: 'edge1', status: 'pending', progressMode: 'status-only' },
          { kind: 'edge', label: 'edge2', status: 'active', progressMode: 'live', progress: 45 },
          { kind: 'central', label: 'central-agent', statusLabel: '等待接收' },
        ]}
      />,
    )

    expect(screen.getByText('深度分析')).toBeInTheDocument()
    expect(screen.getByText('124 / 270')).toBeInTheDocument()
    expect(screen.getByText('edge cluster')).toBeInTheDocument()
    expect(within(screen.getByLabelText('node-progress-lane')).getByText('edge2')).toBeInTheDocument()
    expect(within(screen.getByLabelText('node-progress-lane')).getByText('central-agent')).toBeInTheDocument()
  })
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk npm --prefix console/frontend test -- src/components/workflow-progress/WorkflowProgressPanel.test.tsx`
Expected: FAIL because `WorkflowProgressPanel.tsx` and its styles do not exist

- [ ] **Step 3: Write minimal implementation**

```tsx
import styles from './WorkflowProgressPanel.module.css'

type SummaryCard = { label: string; value: string }
type StageCard = { id: string; label: string; status: string; progress: number; metrics: string[]; detail?: string }
type NodeCard =
  | { kind: 'cluster'; label: string; meta: string }
  | { kind: 'edge'; label: string; status: string; progressMode: 'live' | 'status-only'; progress?: number | null }
  | { kind: 'central'; label: string; statusLabel: string }

export function WorkflowProgressPanel(props: {
  summaryCards: SummaryCard[]
  stageCards: StageCard[]
  nodeCards: NodeCard[]
}) {
  return (
    <section className={styles.panel} aria-label="workflow-progress-panel">
      <div className={styles.summaryGrid}>
        {props.summaryCards.map((card) => (
          <article key={card.label} className={styles.summaryCard}>
            <span>{card.label}</span>
            <strong>{card.value}</strong>
          </article>
        ))}
      </div>

      <div className={styles.contentGrid}>
        <div className={styles.stageColumn}>
          {props.stageCards.map((card) => (
            <article key={card.id} className={styles.stageCard} data-state={card.status}>
              <div className={styles.stageHeader}>
                <strong>{card.label}</strong>
                <span>{card.progress}%</span>
              </div>
              {card.metrics.map((metric) => (
                <p key={metric}>{metric}</p>
              ))}
              {card.detail ? <p>{card.detail}</p> : null}
            </article>
          ))}
        </div>

        <aside className={styles.nodeLane} aria-label="node-progress-lane">
          {props.nodeCards.map((card) => (
            <article key={`${card.kind}-${card.label}`} className={styles.nodeCard}>
              <strong>{card.label}</strong>
              {'meta' in card ? <p>{card.meta}</p> : null}
              {'statusLabel' in card ? <p>{card.statusLabel}</p> : null}
              {'progressMode' in card && card.progressMode === 'live' ? <p>{card.progress}%</p> : null}
            </article>
          ))}
        </aside>
      </div>
    </section>
  )
}
```

```tsx
// WorkspacePage.tsx excerpt
import { WorkflowProgressPanel } from '../components/workflow-progress/WorkflowProgressPanel'

              <WorkflowProgressPanel
                summaryCards={[
                  { label: '任务状态', value: taskSummary.stateLabel },
                  { label: '当前阶段', value: taskSummary.stageLabel },
                  { label: '当前样本', value: taskSummary.filename ?? '等待任务恢复或新提交' },
                  { label: '总体进度', value: `${taskSummary.progress}%` },
                ]}
                stageCards={workflowProgress.stageCards}
                nodeCards={workflowProgress.nodeCards}
              />
```

```ts
// App.tsx excerpt
import {
  buildCentralAgentState,
  buildEdgeNodeCards,
  deriveProgressHealth,
  summarizeStageCounters,
} from './components/workflow-progress/workflowProgress'

  const workflowProgress = {
    stageCards: overviewViewModel.pipeline.map((item) => ({
      id: item.id,
      label: item.label,
      status: item.state,
      progress: item.id === stage ? stageProgress : item.state === 'done' ? 100 : 0,
      metrics: item.id === stage ? summarizeStageCounters(stageCounters) : [],
      detail: item.id === stage ? currentStage.detail : item.detail,
    })),
    nodeCards: [
      ...buildEdgeNodeCards({
        targetEdgeIds: broadcastEnabled ? edges.map((edge) => edge.edge_id) : [selectedEdgeId ?? edges[0]?.edge_id].filter(Boolean) as string[],
        liveEdgeId: selectedEdgeId ?? edges[0]?.edge_id ?? null,
        overallProgress: progress,
        stageProgress,
        stageLabel: currentStage.label,
        taskStatus,
      }),
      {
        kind: 'central' as const,
        label: 'central-agent',
        statusLabel: buildCentralAgentState({
          stage,
          centralReporting: result?.meta.central_reporting ?? null,
        }).label,
      },
    ],
  }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `rtk npm --prefix console/frontend test -- src/components/workflow-progress/WorkflowProgressPanel.test.tsx src/components/workflow-progress/workflowProgress.test.ts`
Expected: PASS with the new component and helper tests

- [ ] **Step 5: Commit**

```bash
rtk git add console/frontend/src/components/workflow-progress/WorkflowProgressPanel.tsx console/frontend/src/components/workflow-progress/WorkflowProgressPanel.module.css console/frontend/src/components/workflow-progress/WorkflowProgressPanel.test.tsx console/frontend/src/pages/WorkspacePage.tsx console/frontend/src/pages/WorkspacePage.module.css console/frontend/src/App.tsx
rtk git commit -m "feat: add workspace workflow progress panel"
```

### Task 5: Lock Down Workspace Regressions

**Files:**
- Modify: `console/frontend/src/App.test.tsx`
- Modify: `console/frontend/src/components/ActiveTaskRail.test.tsx`
- Test: `console/frontend/src/components/workflow-progress/WorkflowProgressPanel.test.tsx`

- [ ] **Step 1: Write the failing regression tests**

```tsx
  it('shows a cluster card plus status-only cards for non-live broadcast edges', async () => {
    vi.mocked(client.getEdges).mockResolvedValue([
      { edge_id: 'edge1', display_name: 'Edge 1', status: 'online', location: 'A', last_reported_at: '2026-04-21T10:00:00Z', threat_count: 0, risk_level: 'low' },
      { edge_id: 'edge2', display_name: 'Edge 2', status: 'online', location: 'B', last_reported_at: '2026-04-21T10:00:00Z', threat_count: 0, risk_level: 'low' },
      { edge_id: 'edge3', display_name: 'Edge 3', status: 'online', location: 'C', last_reported_at: '2026-04-21T10:00:00Z', threat_count: 0, risk_level: 'low' },
    ])
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-broadcast',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 124, total_windows: 270, queued: 146, inflight: 0 },
      message: '深度分析处理中',
      last_progress_at: '2026-04-21T10:00:20Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    fireEvent.click(screen.getByRole('button', { name: /广播对比模式/ }))
    fireEvent.click(screen.getByRole('button', { name: '演示样本' }))
    fireEvent.click(screen.getByRole('button', { name: /tinba/i }))
    fireEvent.click(screen.getByRole('button', { name: /启动演示检测/ }))
    expect(await screen.findByText('edge cluster')).toBeInTheDocument()
    expect(screen.getByText('edge2')).toBeInTheDocument()
    expect(screen.getAllByText('pending').length).toBeGreaterThan(0)
  })

  it('renders a stalled state when the heartbeat is older than the grace window', async () => {
    vi.setSystemTime(new Date('2026-04-21T10:02:00Z'))
    vi.mocked(client.getTaskStatus).mockResolvedValue({
      task_id: 'task-stale-heartbeat',
      status: 'active',
      stage: 'deep_analysis',
      progress: 76,
      overall_progress: 76,
      stage_progress: 45,
      stage_counters: { completed: 124, total_windows: 270, queued: 146, inflight: 0 },
      message: '深度分析处理中',
      last_progress_at: '2026-04-21T10:00:00Z',
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
    const input = screen.getByLabelText('上传 Pcap 样本')
    const file = new File(['pcap'], 'stale-heartbeat.pcap', { type: 'application/octet-stream' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))
    expect(await screen.findByText('进度停滞')).toBeInTheDocument()
  })
```

- [ ] **Step 2: Run test to verify it fails**

Run: `rtk npm --prefix console/frontend test -- src/App.test.tsx src/components/ActiveTaskRail.test.tsx`
Expected: FAIL because the current app does not render the cluster/stalled states

- [ ] **Step 3: Write minimal implementation**

```tsx
// WorkflowProgressPanel.tsx excerpt
{'progressMode' in card && card.progressMode === 'status-only' ? (
  <span className={styles.nodeStatus}>{card.status}</span>
) : null}

{card.kind === 'cluster' ? <span className={styles.nodeMeta}>{card.meta}</span> : null}

// App.tsx excerpt
  const progressHealth = deriveProgressHealth({
    taskStatus,
    lastProgressAt,
    now: nowIso(),
    heartbeatGraceMs: 30_000,
  })

  const workflowProgress = {
    stageCards: overviewViewModel.pipeline.map((item) => ({
      id: item.id,
      label: item.label,
      status: item.id === stage && progressHealth === 'stalled' ? 'stalled' : item.state,
      progress: item.id === stage ? stageProgress : item.state === 'done' ? 100 : 0,
      metrics: item.id === stage ? summarizeStageCounters(stageCounters) : [],
      detail: item.id === stage && progressHealth === 'stalled'
        ? '进度已超过阈值未刷新，请检查当前批次或等待新的心跳。'
        : item.id === stage
          ? currentStage.detail
          : item.detail,
    })),
  }
```

- [ ] **Step 4: Run focused and broad verification**

Run: `rtk npm --prefix console/frontend test -- src/components/workflow-progress/workflowProgress.test.ts src/components/workflow-progress/WorkflowProgressPanel.test.tsx src/App.test.tsx src/components/ActiveTaskRail.test.tsx`
Expected: PASS with all new workspace regressions green

Run: `rtk python -m pytest edge-agent/tests/test_deep_analysis_progress.py edge-agent/tests/test_pipeline_reporting.py -q`
Expected: PASS with the new heartbeat coverage green

- [ ] **Step 5: Commit**

```bash
rtk git add console/frontend/src/App.test.tsx console/frontend/src/components/ActiveTaskRail.test.tsx console/frontend/src/components/workflow-progress/WorkflowProgressPanel.tsx console/frontend/src/components/workflow-progress/WorkflowProgressPanel.module.css console/frontend/src/App.tsx
rtk git commit -m "test: cover workspace progress runtime regressions"
```

## Spec Coverage Check

- `FR1` / `FR2`: Task 4 rebuilds the summary band and stage-first workflow cards.
- `FR3` / `FR4` / `FR5`: Tasks 3-5 add node-lane derivation, single-edge progress, and multi-edge honest degradation.
- `FR6`: Task 3 introduces central-agent state mapping and Task 4 renders it.
- `FR7`: Tasks 3-4 add stage-specific counter summarization.
- `FR8` / `FR10`: Tasks 3 and 5 implement and test `active` vs `slow` vs `stalled` vs recovered rendering.
- `FR9`: Tasks 1-2 add the deep-analysis heartbeat helper and wire it into the runtime loop.

## Placeholder Scan

- No `TODO`, `TBD`, “similar to previous task”, or “write tests for the above” placeholders remain.
- Every code-changing task includes concrete test code, implementation code, commands, and commit messages.

## Type Consistency Check

- Backend helper consistently uses `build_deep_analysis_snapshot`.
- Frontend helper layer consistently uses `buildEdgeNodeCards`, `buildCentralAgentState`, `deriveProgressHealth`, and `summarizeStageCounters`.
- The UI integration task uses the same helper names and keeps `PipelineStage` / `CentralReportingMeta` aligned with `console/frontend/src/types/api.ts`.
