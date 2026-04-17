# Central, Console, and Competition Presentation Implementation Plan

> **Status Update (2026-04-18):** IN_PROGRESS
>
> Completed:
> - central-agent incidents support (central-agent/app/models.py)
> - console incident-first rendering (console/frontend/src/lib/view-models.ts, ResultArchive.tsx)
> - Competition docs created (docs/比赛文档/)
>
> Remaining:
> - Final verification that central and console agree on main risk story for demo samples

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make central and console consume the same incident-aware result contract, render an incident-first risk story, and ship a separate human-facing competition doc pack.

**Architecture:** Extend central compatibility first, then switch the console to incident-first rendering, and finally write competition-facing docs under `docs/比赛文档` that accurately describe the implemented runtime behavior.

**Tech Stack:** Python, Pydantic, React, TypeScript, Vitest, unittest, Markdown

---

## File Structure

- Modify: `central-agent/app/models.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/frontend/src/components/ResultArchive.tsx`
- Modify: `console/frontend/src/components/ResultArchive.test.tsx`
- Modify: `console/frontend/src/lib/view-models.ts`
- Modify: `console/frontend/src/App.test.tsx`
- Create: `docs/比赛文档/README.md`
- Create: `docs/比赛文档/项目概览.md`
- Create: `docs/比赛文档/系统架构与部署说明.md`
- Create: `docs/比赛文档/演示与测试数据说明.md`

---

### Task 1: Extend Central and Backend Consumption

**Files:**
- Modify: `central-agent/app/models.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Update central models to accept incident-aware payloads**

```python
class EdgeReportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="edge-intel/v1", max_length=64)
    summary: dict[str, Any] = Field(default_factory=dict)
    threats: list[ThreatItem] = Field(default_factory=list)
    statistics: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
```

- [ ] **Step 2: Verify control-plane compatibility**

Run: `rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v`

Expected: PASS after the backend consumes incident-aware fields.

### Task 2: Render Incident-First Results in the Console

**Files:**
- Modify: `console/frontend/src/components/ResultArchive.tsx`
- Modify: `console/frontend/src/components/ResultArchive.test.tsx`
- Modify: `console/frontend/src/lib/view-models.ts`
- Modify: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Write or update tests for incident-first rendering**

```tsx
it('renders incidents before raw threat detail', () => {
  render(
    <ResultArchive
      result={{
        meta: { task_id: 'task-1', timestamp: '2026-04-16T00:00:00Z', agent_version: 'edge-agent-v1', processing_time_ms: 1000 },
        statistics: {
          total_packets: 500,
          total_flows: 95,
          normal_flows_dropped: 4,
          anomaly_flows_detected: 91,
          svm_filter_rate: '4.21%',
          bandwidth_reduction: '94.0%',
        },
        incidents: [
          {
            incident_id: 'incident-001',
            headline: 'Suspicious activity toward 10.0.0.10:445',
            final_label: 'Suspicious',
            risk_level: 'high',
            supporting_threat_count: 5,
            top_evidence_signals: ['dst_port_445'],
            primary_five_tuples: [],
            rationale: '5 related flows grouped together.',
          },
        ],
        threats: [],
        metrics: { original_pcap_size_bytes: 1000, json_output_size_bytes: 100, bandwidth_saved_percent: 90 },
      }}
    />,
  )

  expect(screen.getByText('Suspicious activity toward 10.0.0.10:445')).toBeInTheDocument()
})
```

- [ ] **Step 2: Render incidents before raw threats**

```tsx
const incidents = result.incidents ?? []
const hasIncidents = incidents.length > 0

{hasIncidents && (
  <section aria-label="事件结论">
    {incidents.map((incident) => (
      <article key={incident.incident_id}>
        <h3>{incident.headline}</h3>
        <p>{incident.rationale}</p>
      </article>
    ))}
  </section>
)}
```

- [ ] **Step 3: Verify frontend rendering**

Run:
- `rtk /root/anxun/.venv/bin.pytest -q console/frontend/src/components/ResultArchive.test.tsx`
- `rtk /root/anxun/.venv/bin.pytest -q console/frontend/src/App.test.tsx`

Expected: PASS

### Task 3: Write the Human-Facing Competition Docs

**Files:**
- Create: `docs/比赛文档/README.md`
- Create: `docs/比赛文档/项目概览.md`
- Create: `docs/比赛文档/系统架构与部署说明.md`
- Create: `docs/比赛文档/演示与测试数据说明.md`

- [ ] **Step 1: Create the directory entry doc**

```markdown
# 比赛文档

本目录用于给评委、老师、项目合作者和演示现场观众阅读。

它只放“人看的说明材料”，不承担 agent 执行计划、spec、追踪状态等机器工作流职责。
```

- [ ] **Step 2: Write the three human-facing companion docs**

Required topics:
- 项目定位与问题背景
- `1 个 llm-service + 多个 edge-agent` 的架构语义
- 默认单 edge 与显式广播模式的区别
- 推荐演示路径与测试样本口径

- [ ] **Step 3: Verify these docs stay outside the superpowers system**

Run:
- `rtk find docs/比赛文档 -maxdepth 1 -type f | sort`
- `rtk rg -n "^---$|^name:|^description:|^type:|^status:" docs/比赛文档`

Expected:
- all intended Markdown docs exist
- no `docs/superpowers` metadata frontmatter appears in them

### Task 4: Commit the Workstream

**Files:**
- Modify: `central-agent/app/models.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/frontend/src/components/ResultArchive.tsx`
- Modify: `console/frontend/src/components/ResultArchive.test.tsx`
- Modify: `console/frontend/src/lib/view-models.ts`
- Modify: `console/frontend/src/App.test.tsx`
- Create: `docs/比赛文档/README.md`
- Create: `docs/比赛文档/项目概览.md`
- Create: `docs/比赛文档/系统架构与部署说明.md`
- Create: `docs/比赛文档/演示与测试数据说明.md`

- [ ] **Step 1: Commit the central, console, and competition-doc work**

```bash
rtk git add central-agent/app/models.py console/backend/app/central_client.py console/backend/tests/test_control_plane.py console/frontend/src/components/ResultArchive.tsx console/frontend/src/components/ResultArchive.test.tsx console/frontend/src/lib/view-models.ts console/frontend/src/App.test.tsx docs/比赛文档/README.md docs/比赛文档/项目概览.md docs/比赛文档/系统架构与部署说明.md docs/比赛文档/演示与测试数据说明.md
rtk git commit -m "feat: render incident-first demo results and competition docs"
```

Expected: one focused commit that only touches Workstream D files.
