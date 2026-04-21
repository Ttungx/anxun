# Streaming Windowed Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current offline batch-style detection flow with a simulation-safe streaming workflow that uses post-SVM mixed windows, exposes real per-stage progress, and stops `console` from marking long-running Tinba tasks as failed while the edge pipeline is still alive.

**Architecture:** First make `console/backend` lifecycle-aware so polling no longer invents failures. Then add structured progress and stage counters in `edge-agent`, followed by a dedicated post-SVM window manager and bounded deep-analysis scheduler. Finally update the frontend to render the new stage model and verify the Tinba regression end-to-end.

**Tech Stack:** FastAPI, httpx, asyncio, Python unittest/pytest-style test execution, React, TypeScript, Vitest, Docker Compose

---

## File Structure

- Modify: `console/backend/app/main.py`
  Purpose: Console-side task lifecycle, edge polling, status passthrough, soft/hard timeout semantics.
- Modify: `console/backend/tests/test_demo_samples.py`
  Purpose: Regression coverage for long-running edge tasks, stalled states, and real progress passthrough.
- Modify: `edge-agent/app/main.py`
  Purpose: Core task model, stage enums, progress counters, pipeline orchestration, result aggregation.
- Create: `edge-agent/app/windowing.py`
  Purpose: Mixed-window reassembly logic for suspicious flows after SVM.
- Create: `edge-agent/app/deep_analysis_scheduler.py`
  Purpose: Bounded concurrency, queueing, merge, and promotion rules for deep analysis windows.
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
  Purpose: Contract coverage for task lifecycle, progress fields, and stage transitions.
- Create: `edge-agent/tests/test_windowing.py`
  Purpose: Unit tests for packet/time/idle/FIN-RST window closure and single-active-window rules.
- Create: `edge-agent/tests/test_deep_analysis_scheduler.py`
  Purpose: Unit tests for concurrency limits, merge behavior, and promotion thresholds.
- Modify: `console/frontend/src/types/api.ts`
  Purpose: Add new task lifecycle and progress contract types.
- Modify: `console/frontend/src/components/PipelinePanel.tsx`
  Purpose: Render six real stages, per-stage counters, stalled state copy, and real percentages.
- Modify: `console/frontend/src/components/WorkflowChain.tsx`
  Purpose: Align overview chain with the expanded stage model.
- Modify: `console/frontend/src/App.tsx`
  Purpose: Consume the richer status payload and preserve stalled-vs-failed semantics in polling.
- Modify: `console/frontend/src/App.test.tsx`
  Purpose: Regression coverage for stalled tasks, real stage progress, and Tinba-like slow flows.
- Modify: `docs/references/api_specs.md`
  Purpose: Document the new task status schema so backend and frontend stay aligned.

## Task 1: Make `console/backend` Lifecycle-Aware Instead Of Timeout-Failing

**Files:**
- Modify: `console/backend/app/main.py`
- Test: `console/backend/tests/test_demo_samples.py`
- Doc: `docs/references/api_specs.md`

- [ ] **Step 1: Write the failing backend tests for `active` and `stalled` edge tasks**

```python
def test_process_detection_marks_long_running_edge_as_stalled_not_failed(self):
    async def run_test():
        task_id = "task-stalled"
        file_path = self.upload_dir / "demo_case.pcap"
        file_path.write_bytes(b"payload")
        main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

        class FakeAioFile:
            async def __aenter__(self):
                return self
            async def __aexit__(self, exc_type, exc, tb):
                return False
            async def read(self):
                return b"payload"

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self._payload

        async def fake_sleep(*args, **kwargs):
            return None

        running = FakeResponse(
            {
                "status": "active",
                "stage": "deep_analysis",
                "progress": 68,
                "overall_progress": 68,
                "stage_progress": 42,
                "stage_counters": {"completed": 21, "total": 50, "queued": 29},
                "message": "deep analysis running",
                "last_progress_at": "2026-04-20T14:20:00Z",
            }
        )

        with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-stalled"})), patch.object(
            main.httpx, "get", side_effect=[running] * (main.EDGE_AGENT_POLL_SOFT_LIMIT + 1)
        ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
            main.aiofiles, "open", return_value=FakeAioFile()
        ):
            await main.process_detection(task_id, file_path, len(b"payload"), "http://edge-agent:8002")

        self.assertEqual(main.tasks[task_id]["status"], "stalled")
        self.assertEqual(main.tasks[task_id]["stage"], "deep_analysis")
        self.assertEqual(main.tasks[task_id]["progress"], 68)
        self.assertEqual(main.tasks[task_id]["stage_progress"], 42)
        self.assertEqual(main.tasks[task_id]["stage_counters"]["queued"], 29)
        self.assertNotEqual(main.tasks[task_id]["stage"], "failed")

    import asyncio
    asyncio.run(run_test())
```

```python
def test_process_detection_passthroughs_real_edge_progress(self):
    async def run_test():
        task_id = "task-progress"
        file_path = self.upload_dir / "demo_case.pcap"
        file_path.write_bytes(b"payload")
        main.initialize_task(task_id, "demo_case.pcap", len(b"payload"))

        class FakeAioFile:
            async def __aenter__(self):
                return self
            async def __aexit__(self, exc_type, exc, tb):
                return False
            async def read(self):
                return b"payload"

        class FakeResponse:
            def __init__(self, payload):
                self._payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self._payload

        async def fake_sleep(*args, **kwargs):
            return None

        with patch.object(main.httpx, "post", return_value=FakeResponse({"task_id": "agent-progress"})), patch.object(
            main.httpx,
            "get",
            side_effect=[
                FakeResponse(
                    {
                        "status": "active",
                        "stage": "svm_prefilter",
                        "progress": 31,
                        "overall_progress": 31,
                        "stage_progress": 12,
                        "stage_counters": {"processed": 120, "total": 950},
                        "message": "prefiltering",
                        "last_progress_at": "2026-04-20T14:21:00Z",
                    }
                ),
                FakeResponse({"meta": {"task_id": task_id}, "statistics": {}, "threats": [], "metrics": {}}),
            ],
        ), patch.object(main.asyncio, "sleep", new=fake_sleep), patch.object(
            main.aiofiles, "open", return_value=FakeAioFile()
        ):
            result = await main._process_single_edge_detection(
                task_id, b"payload", "demo_case.pcap", "edge1", "http://edge-agent:8002", len(b"payload")
            )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(main.tasks[task_id]["progress"], 31)
        self.assertEqual(main.tasks[task_id]["stage_progress"], 12)
        self.assertEqual(main.tasks[task_id]["stage_counters"]["processed"], 120)

    import asyncio
    asyncio.run(run_test())
```

- [ ] **Step 2: Run the backend tests and verify the new scenarios fail**

Run:

```bash
rtk proxy pytest /root/anxun/console/backend/tests/test_demo_samples.py -k "stalled or passthroughs_real_edge_progress" -q
```

Expected: FAIL because `console/backend/app/main.py` does not expose `EDGE_AGENT_POLL_SOFT_LIMIT`, `stage_progress`, or `stage_counters`, and still marks long-running tasks as `failed`.

- [ ] **Step 3: Add lifecycle and progress fields to the console task model**

Update `console/backend/app/main.py` near the task schema and initializer:

```python
EDGE_AGENT_POLL_SOFT_LIMIT = int(os.getenv("EDGE_AGENT_POLL_SOFT_LIMIT", "120"))
EDGE_AGENT_POLL_HARD_LIMIT = int(os.getenv("EDGE_AGENT_POLL_HARD_LIMIT", "1800"))

class TaskStatus(BaseModel):
    task_id: str
    status: str
    stage: str
    progress: int
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = Field(default_factory=dict)
    message: str = ""
    last_progress_at: Optional[str] = None

def initialize_task(task_id: str, filename: str, original_size: int) -> None:
    tasks[task_id] = {
        "task_id": task_id,
        "filename": filename,
        "original_size": original_size,
        "status": "active",
        "stage": "pending",
        "progress": 0,
        "overall_progress": 0,
        "stage_progress": 0,
        "stage_counters": {},
        "message": "",
        "last_progress_at": None,
    }
```

- [ ] **Step 4: Replace the fixed stage mapping with real lifecycle passthrough plus stalled semantics**

Update `_process_single_edge_detection()` in `console/backend/app/main.py`:

```python
soft_timeout_reached = False

for attempt in range(EDGE_AGENT_POLL_HARD_LIMIT):
    status_response = httpx.get(f"{edge_url}/api/status/{edge_agent_task_id}", timeout=10)
    status_response.raise_for_status()
    status_data = status_response.json()

    edge_status = status_data.get("status", "active")
    edge_stage = status_data.get("stage", "pending")
    overall_progress = int(status_data.get("overall_progress", status_data.get("progress", 0)))
    stage_progress = int(status_data.get("stage_progress", overall_progress))
    stage_counters = status_data.get("stage_counters", {}) or {}
    message = status_data.get("message", "")
    last_progress_at = status_data.get("last_progress_at")

    tasks[task_id]["stage"] = edge_stage
    tasks[task_id]["progress"] = overall_progress
    tasks[task_id]["overall_progress"] = overall_progress
    tasks[task_id]["stage_progress"] = stage_progress
    tasks[task_id]["stage_counters"] = stage_counters
    tasks[task_id]["last_progress_at"] = last_progress_at
    tasks[task_id]["message"] = message

    if edge_status == "completed" or edge_stage == "completed":
        ...

    if edge_status == "failed" or edge_stage == "failed":
        ...

    if attempt >= EDGE_AGENT_POLL_SOFT_LIMIT and edge_status == "active":
        tasks[task_id]["status"] = "stalled"
        tasks[task_id]["message"] = message or "当前阶段耗时偏长，但任务仍在运行"
        soft_timeout_reached = True
    else:
        tasks[task_id]["status"] = edge_status

    await asyncio.sleep(1)
else:
    tasks[task_id]["status"] = "failed"
    tasks[task_id]["stage"] = tasks[task_id].get("stage", "failed")
    tasks[task_id]["error"] = "Task hard timeout exceeded"
    tasks[task_id]["message"] = "检测超时，任务在硬超时内未完成"
```

- [ ] **Step 5: Expose the richer status payload from `/api/status/{task_id}` and update the API reference**

Update `console/backend/app/main.py` and `docs/references/api_specs.md`:

```python
return TaskStatus(
    task_id=task_id,
    status=task.get("status", "unknown"),
    stage=task.get("stage", "unknown"),
    progress=task.get("progress", 0),
    overall_progress=task.get("overall_progress", task.get("progress", 0)),
    stage_progress=task.get("stage_progress", 0),
    stage_counters=task.get("stage_counters", {}),
    message=task.get("message", ""),
    last_progress_at=task.get("last_progress_at"),
)
```

```json
{
  "task_id": "uuid",
  "status": "active|stalled|failed|completed",
  "stage": "packet_intake|flow_sketch|svm_prefilter|windowed_reassembly|deep_analysis|archive_report|completed|failed",
  "progress": 68,
  "overall_progress": 68,
  "stage_progress": 42,
  "stage_counters": { "completed": 21, "total": 50, "queued": 29 },
  "message": "deep analysis running",
  "last_progress_at": "2026-04-20T14:20:00Z"
}
```

- [ ] **Step 6: Run the focused backend tests and then the full demo-sample backend suite**

Run:

```bash
rtk proxy pytest /root/anxun/console/backend/tests/test_demo_samples.py -k "stalled or passthroughs_real_edge_progress or timeout" -q
rtk proxy pytest /root/anxun/console/backend/tests/test_demo_samples.py -q
```

Expected: PASS for the new lifecycle assertions and no regression in existing demo-sample tests.

- [ ] **Step 7: Commit the console/backend lifecycle changes**

```bash
rtk git add console/backend/app/main.py console/backend/tests/test_demo_samples.py docs/references/api_specs.md
rtk git commit -m "feat: add lifecycle-aware console task polling"
```

## Task 2: Add Structured Progress And Expanded Stage Contract To `edge-agent`

**Files:**
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_pipeline_reporting.py`
- Modify: `console/frontend/src/types/api.ts`

- [ ] **Step 1: Write failing edge-agent tests for the expanded status contract**

Add to `edge-agent/tests/test_pipeline_reporting.py`:

```python
async def test_status_payload_includes_stage_progress_and_counters(self):
    task = main.Task(task_id="task-progress")
    task.status = "active"
    task.stage = "svm_prefilter"
    task.progress = 31
    task.overall_progress = 31
    task.stage_progress = 12
    task.stage_counters = {"processed": 120, "total": 950}
    task.last_progress_at = "2026-04-20T14:21:00Z"
    main.tasks[task.task_id] = task

    payload = await main.get_task_status(task.task_id)

    self.assertEqual(payload.status, "active")
    self.assertEqual(payload.stage, "svm_prefilter")
    self.assertEqual(payload.overall_progress, 31)
    self.assertEqual(payload.stage_progress, 12)
    self.assertEqual(payload.stage_counters["processed"], 120)
    self.assertEqual(payload.last_progress_at, "2026-04-20T14:21:00Z")
```

```python
async def test_pipeline_sets_real_stage_names_before_completion(self):
    task = main.Task(task_id="task-stage-contract", pcap_path="/tmp/fake.pcap", pcap_size=128)
    main.tasks[task.task_id] = task

    flow_processor = SimpleNamespace(process_pcap=lambda _: ([], {"total_packets": 0}))
    tokenizer = SimpleNamespace()

    with patch.object(main, "FlowProcessor", return_value=flow_processor), patch.object(
        main, "TrafficTokenizer", return_value=tokenizer
    ):
        await main.run_detection_pipeline(task.task_id)

    self.assertIn(task.status, {"active", "completed"})
    self.assertEqual(task.stage, main.TaskStage.COMPLETED)
    self.assertGreaterEqual(task.overall_progress, 0)
```

- [ ] **Step 2: Run the focused edge-agent tests and verify they fail on missing fields/stages**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_pipeline_reporting.py -k "stage_progress or stage_contract" -q
```

Expected: FAIL because `Task`, `TaskStatus`, and `get_task_status()` do not currently expose `overall_progress`, `stage_progress`, `stage_counters`, or the new stage names.

- [ ] **Step 3: Expand the edge-agent task model and stage enum**

Update `edge-agent/app/main.py`:

```python
class TaskStage(str, Enum):
    PENDING = "pending"
    PACKET_INTAKE = "packet_intake"
    FLOW_SKETCH = "flow_sketch"
    SVM_PREFILTER = "svm_prefilter"
    WINDOWED_REASSEMBLY = "windowed_reassembly"
    DEEP_ANALYSIS = "deep_analysis"
    ARCHIVE_REPORT = "archive_report"
    COMPLETED = "completed"
    FAILED = "failed"

class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    stage: str
    progress: int
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = Field(default_factory=dict)
    message: str = ""
    last_progress_at: Optional[str] = None

@dataclass
class Task:
    task_id: str
    ...
    status: str = "active"
    stage: TaskStage = TaskStage.PENDING
    progress: int = 0
    overall_progress: int = 0
    stage_progress: int = 0
    stage_counters: Dict[str, int] = field(default_factory=dict)
    last_progress_at: Optional[str] = None
```

- [ ] **Step 4: Centralize progress updates so every stage writes counters and timestamps consistently**

Add a helper in `edge-agent/app/main.py`:

```python
def update_task_progress(
    task: Task,
    *,
    stage: TaskStage,
    overall_progress: int,
    stage_progress: int,
    counters: Dict[str, int],
    message: str,
) -> None:
    task.status = "active"
    task.stage = stage
    task.progress = overall_progress
    task.overall_progress = overall_progress
    task.stage_progress = stage_progress
    task.stage_counters = counters
    task.message = message
    task.last_progress_at = datetime.now(timezone.utc).isoformat()
    task.updated_at = time.time()
```

Use this helper instead of directly assigning `task.stage`, `task.progress`, and `task.message`.

- [ ] **Step 5: Return the richer contract from `edge-agent` status API and align frontend types**

Update `edge-agent/app/main.py` and `console/frontend/src/types/api.ts`:

```python
@app.get("/api/status/{task_id}")
async def get_task_status(task_id: str) -> TaskStatusResponse:
    task = tasks[task_id]
    return TaskStatusResponse(
        task_id=task_id,
        status=task.status,
        stage=task.stage.value if isinstance(task.stage, TaskStage) else str(task.stage),
        progress=task.overall_progress,
        overall_progress=task.overall_progress,
        stage_progress=task.stage_progress,
        stage_counters=task.stage_counters,
        message=task.message,
        last_progress_at=task.last_progress_at,
    )
```

```ts
export type PipelineStage =
  | 'pending'
  | 'packet_intake'
  | 'flow_sketch'
  | 'svm_prefilter'
  | 'windowed_reassembly'
  | 'deep_analysis'
  | 'archive_report'
  | 'completed'
  | 'failed'

export interface TaskStatus {
  task_id: string
  status: 'active' | 'stalled' | 'failed' | 'completed'
  stage: PipelineStage
  progress: number
  overall_progress: number
  stage_progress: number
  stage_counters: Record<string, number>
  message: string
  last_progress_at?: string | null
}
```

- [ ] **Step 6: Run the edge-agent pipeline tests and the frontend typecheck-adjacent test command**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_pipeline_reporting.py -q
rtk proxy npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected: The edge-agent test suite passes. The frontend test run may fail because UI and mocks still use old stage names; do not fix that in this task beyond type alignment.

- [ ] **Step 7: Commit the status-contract changes**

```bash
rtk git add edge-agent/app/main.py edge-agent/tests/test_pipeline_reporting.py console/frontend/src/types/api.ts
rtk git commit -m "feat: add structured edge-agent progress contract"
```

## Task 3: Implement Post-SVM Mixed Window Reassembly

**Files:**
- Create: `edge-agent/app/windowing.py`
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_windowing.py`

- [ ] **Step 1: Write failing unit tests for mixed-window closure rules**

Create `edge-agent/tests/test_windowing.py`:

```python
from app.windowing import PacketEnvelope, SuspiciousWindowManager


def test_window_closes_on_packet_limit():
    manager = SuspiciousWindowManager(packet_limit=4, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.1", 12345, "8.8.8.8", 443, "TCP")

    windows = []
    for idx in range(4):
        windows.extend(
            manager.ingest(
                flow_key=flow_key,
                packet=PacketEnvelope(timestamp=idx * 0.1, tcp_flags=set(), payload_preview=f"pkt-{idx}"),
            )
        )

    assert len(windows) == 1
    assert windows[0].close_reason == "packet_limit"
    assert windows[0].packet_count == 4
```

```python
def test_window_closes_on_idle_timeout_and_single_active_window():
    manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.5", 1111, "10.0.0.8", 80, "TCP")

    manager.ingest(
        flow_key=flow_key,
        packet=PacketEnvelope(timestamp=0.0, tcp_flags=set(), payload_preview="hello"),
    )
    closed = manager.flush_idle(now=1.1)

    assert len(closed) == 1
    assert closed[0].close_reason == "idle_timeout"
    assert manager.active_window_count(flow_key) == 0
```

```python
def test_window_closes_on_fin_or_rst():
    manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
    flow_key = ("10.0.0.5", 1111, "10.0.0.8", 80, "TCP")

    closed = manager.ingest(
        flow_key=flow_key,
        packet=PacketEnvelope(timestamp=0.5, tcp_flags={"FIN"}, payload_preview="bye"),
    )

    assert len(closed) == 1
    assert closed[0].close_reason == "flow_closed"
```

- [ ] **Step 2: Run the new windowing tests to verify they fail**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_windowing.py -q
```

Expected: FAIL because `edge-agent/app/windowing.py` does not exist yet.

- [ ] **Step 3: Implement `SuspiciousWindowManager` in a dedicated module**

Create `edge-agent/app/windowing.py`:

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import uuid

FlowKey = Tuple[str, int, str, int, str]

@dataclass
class PacketEnvelope:
    timestamp: float
    tcp_flags: set[str]
    payload_preview: str

@dataclass
class SuspiciousWindow:
    window_id: str
    flow_key: FlowKey
    started_at: float
    last_seen_at: float
    packet_count: int = 0
    payload_preview: List[str] = field(default_factory=list)
    close_reason: Optional[str] = None

class SuspiciousWindowManager:
    def __init__(self, packet_limit: int, time_limit_seconds: float, idle_timeout_seconds: float):
        self.packet_limit = packet_limit
        self.time_limit_seconds = time_limit_seconds
        self.idle_timeout_seconds = idle_timeout_seconds
        self._active: Dict[FlowKey, SuspiciousWindow] = {}

    def active_window_count(self, flow_key: FlowKey) -> int:
        return 1 if flow_key in self._active else 0

    def ingest(self, *, flow_key: FlowKey, packet: PacketEnvelope) -> List[SuspiciousWindow]:
        window = self._active.get(flow_key)
        if window is None:
            window = SuspiciousWindow(
                window_id=str(uuid.uuid4()),
                flow_key=flow_key,
                started_at=packet.timestamp,
                last_seen_at=packet.timestamp,
            )
            self._active[flow_key] = window

        window.packet_count += 1
        window.last_seen_at = packet.timestamp
        window.payload_preview.append(packet.payload_preview)

        if "FIN" in packet.tcp_flags or "RST" in packet.tcp_flags:
            return [self._close(flow_key, "flow_closed")]
        if window.packet_count >= self.packet_limit:
            return [self._close(flow_key, "packet_limit")]
        if (window.last_seen_at - window.started_at) >= self.time_limit_seconds:
            return [self._close(flow_key, "time_limit")]
        return []

    def flush_idle(self, *, now: float) -> List[SuspiciousWindow]:
        closed: List[SuspiciousWindow] = []
        for flow_key, window in list(self._active.items()):
            if (now - window.last_seen_at) >= self.idle_timeout_seconds:
                closed.append(self._close(flow_key, "idle_timeout"))
        return closed

    def _close(self, flow_key: FlowKey, reason: str) -> SuspiciousWindow:
        window = self._active.pop(flow_key)
        window.close_reason = reason
        return window
```

- [ ] **Step 4: Integrate windowing into `run_detection_pipeline()` after SVM hits**

Update `edge-agent/app/main.py` inside the current SVM loop:

```python
window_manager = SuspiciousWindowManager(packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1)
queued_windows: List[SuspiciousWindow] = []

for i, flow in enumerate(flows):
    features = flow_processor.extract_statistical_features(flow)
    svm_result = await call_svm_service(features)

    if svm_result.get("prediction", 0) == 1:
        for packet in flow_processor.iter_packets(flow):
            queued_windows.extend(
                window_manager.ingest(
                    flow_key=flow.five_tuple.as_key(),
                    packet=PacketEnvelope(
                        timestamp=packet.timestamp,
                        tcp_flags=packet.tcp_flags,
                        payload_preview=packet.preview_text,
                    ),
                )
            )
        queued_windows.extend(window_manager.flush_idle(now=flow.end_time or flow.start_time))

    update_task_progress(
        task,
        stage=TaskStage.WINDOWED_REASSEMBLY if queued_windows else TaskStage.SVM_PREFILTER,
        overall_progress=min(60, 20 + int((i / max(total_flows, 1)) * 40)),
        stage_progress=int((i / max(total_flows, 1)) * 100),
        counters={"processed": i + 1, "total": total_flows, "windows_queued": len(queued_windows)},
        message="粗筛后窗口重组中" if queued_windows else "SVM 粗筛中",
    )
```

- [ ] **Step 5: Run the windowing unit tests and pipeline reporting tests**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_windowing.py -q
rtk proxy pytest /root/anxun/edge-agent/tests/test_pipeline_reporting.py -q
```

Expected: PASS for the new window manager tests and no regressions in pipeline reporting after integration.

- [ ] **Step 6: Commit the mixed-window reassembly changes**

```bash
rtk git add edge-agent/app/windowing.py edge-agent/app/main.py edge-agent/tests/test_windowing.py edge-agent/tests/test_pipeline_reporting.py
rtk git commit -m "feat: add post-svm mixed window reassembly"
```

## Task 4: Add Bounded Deep-Analysis Scheduling, Merge, And Promotion Rules

**Files:**
- Create: `edge-agent/app/deep_analysis_scheduler.py`
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_deep_analysis_scheduler.py`

- [ ] **Step 1: Write failing scheduler tests for concurrency, merge, and promotion**

Create `edge-agent/tests/test_deep_analysis_scheduler.py`:

```python
from app.deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow


def test_scheduler_respects_concurrency_limit():
    scheduler = DeepAnalysisScheduler(max_inflight=2)
    windows = [ScheduledWindow(window_id=f"w{i}", flow_key=("a", 1, "b", 2, "TCP")) for i in range(4)]

    for window in windows:
        scheduler.enqueue(window)

    started = scheduler.start_available()

    assert len(started) == 2
    assert scheduler.inflight_count == 2
    assert scheduler.queued_count == 2
```

```python
def test_scheduler_merges_adjacent_windows_for_same_flow():
    scheduler = DeepAnalysisScheduler(max_inflight=1, merge_gap_seconds=0.5)
    first = ScheduledWindow(window_id="w1", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.0, last_seen_at=1.5)
    second = ScheduledWindow(window_id="w2", flow_key=("a", 1, "b", 2, "TCP"), started_at=1.6, last_seen_at=2.0)

    scheduler.enqueue(first)
    scheduler.enqueue(second)

    assert scheduler.queued_count == 1
```

```python
def test_scheduler_requires_promotion_for_low_confidence_window():
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85)
    scheduler.enqueue(ScheduledWindow(window_id="w-low", flow_key=("a", 1, "b", 2, "TCP"), svm_confidence=0.40))

    assert scheduler.queued_count == 0
    assert scheduler.pending_promotion_count == 1
```

- [ ] **Step 2: Run the new scheduler tests and verify they fail**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_deep_analysis_scheduler.py -q
```

Expected: FAIL because `edge-agent/app/deep_analysis_scheduler.py` does not exist yet.

- [ ] **Step 3: Implement the scheduler module**

Create `edge-agent/app/deep_analysis_scheduler.py`:

```python
from dataclasses import dataclass, field
from typing import List, Tuple

FlowKey = Tuple[str, int, str, int, str]

@dataclass
class ScheduledWindow:
    window_id: str
    flow_key: FlowKey
    started_at: float = 0.0
    last_seen_at: float = 0.0
    svm_confidence: float = 1.0
    payload_preview: List[str] = field(default_factory=list)

class DeepAnalysisScheduler:
    def __init__(self, max_inflight: int, merge_gap_seconds: float = 0.5, promotion_confidence: float = 0.85):
        self.max_inflight = max_inflight
        self.merge_gap_seconds = merge_gap_seconds
        self.promotion_confidence = promotion_confidence
        self._queue: List[ScheduledWindow] = []
        self._inflight: List[ScheduledWindow] = []
        self._pending_promotion: List[ScheduledWindow] = []

    @property
    def queued_count(self) -> int:
        return len(self._queue)

    @property
    def inflight_count(self) -> int:
        return len(self._inflight)

    @property
    def pending_promotion_count(self) -> int:
        return len(self._pending_promotion)

    def enqueue(self, window: ScheduledWindow) -> None:
        if window.svm_confidence < self.promotion_confidence:
            self._pending_promotion.append(window)
            return
        if self._queue and self._queue[-1].flow_key == window.flow_key and (window.started_at - self._queue[-1].last_seen_at) <= self.merge_gap_seconds:
            self._queue[-1].last_seen_at = max(self._queue[-1].last_seen_at, window.last_seen_at)
            self._queue[-1].payload_preview.extend(window.payload_preview)
            return
        self._queue.append(window)

    def start_available(self) -> List[ScheduledWindow]:
        started: List[ScheduledWindow] = []
        while self._queue and len(self._inflight) < self.max_inflight:
            window = self._queue.pop(0)
            self._inflight.append(window)
            started.append(window)
        return started

    def mark_done(self, window_id: str) -> None:
        self._inflight = [item for item in self._inflight if item.window_id != window_id]
```

- [ ] **Step 4: Use the scheduler inside deep analysis instead of iterating every suspicious unit serially**

Update `edge-agent/app/main.py`:

```python
scheduler = DeepAnalysisScheduler(max_inflight=2, merge_gap_seconds=0.5, promotion_confidence=0.85)
for window in queued_windows:
    scheduler.enqueue(
        ScheduledWindow(
            window_id=window.window_id,
            flow_key=window.flow_key,
            started_at=window.started_at,
            last_seen_at=window.last_seen_at,
            svm_confidence=window.svm_confidence,
            payload_preview=window.payload_preview,
        )
    )

while scheduler.queued_count or scheduler.inflight_count:
    for scheduled in scheduler.start_available():
        threat = await analyze_window(scheduled)
        threats.append(threat)
        scheduler.mark_done(scheduled.window_id)
    update_task_progress(
        task,
        stage=TaskStage.DEEP_ANALYSIS,
        overall_progress=65 + int((len(threats) / max(task.stage_counters.get("total_windows", 1), 1)) * 25),
        stage_progress=int((len(threats) / max(task.stage_counters.get("total_windows", 1), 1)) * 100),
        counters={
            "completed": len(threats),
            "queued": scheduler.queued_count,
            "inflight": scheduler.inflight_count,
            "total_windows": task.stage_counters.get("total_windows", len(queued_windows)),
        },
        message="深度分析处理中",
    )
```

- [ ] **Step 5: Run scheduler tests plus the full edge-agent test set touched so far**

Run:

```bash
rtk proxy pytest /root/anxun/edge-agent/tests/test_deep_analysis_scheduler.py -q
rtk proxy pytest /root/anxun/edge-agent/tests/test_windowing.py /root/anxun/edge-agent/tests/test_pipeline_reporting.py -q
```

Expected: PASS for scheduler rules and the previously-added window/progress coverage.

- [ ] **Step 6: Commit the bounded deep-analysis scheduler**

```bash
rtk git add edge-agent/app/deep_analysis_scheduler.py edge-agent/app/main.py edge-agent/tests/test_deep_analysis_scheduler.py edge-agent/tests/test_windowing.py edge-agent/tests/test_pipeline_reporting.py
rtk git commit -m "feat: add bounded deep analysis scheduling"
```

## Task 5: Update The Frontend To Render Real Stages, Counters, And `stalled`

**Files:**
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/components/PipelinePanel.tsx`
- Modify: `console/frontend/src/components/WorkflowChain.tsx`
- Modify: `console/frontend/src/App.tsx`
- Test: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Write failing frontend tests for stalled copy and per-stage counters**

Add to `console/frontend/src/App.test.tsx`:

```tsx
it('renders stalled deep-analysis progress instead of a failed task', async () => {
  vi.mocked(client.getDemoSamples).mockResolvedValue([])
  vi.mocked(client.uploadPcap).mockResolvedValue({
    status: 'accepted',
    task_id: 'task-stalled-ui',
    message: '任务已创建',
  })
  vi.mocked(client.getTaskStatus).mockResolvedValue({
    task_id: 'task-stalled-ui',
    status: 'stalled',
    stage: 'deep_analysis',
    progress: 68,
    overall_progress: 68,
    stage_progress: 42,
    stage_counters: { completed: 21, total: 50, queued: 29, inflight: 2 },
    message: '当前阶段耗时偏长',
    last_progress_at: '2026-04-20T14:20:00Z',
  })

  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
  const input = screen.getByLabelText('上传 Pcap 样本')
  const file = new File(['pcap'], 'slow.pcap', { type: 'application/octet-stream' })
  fireEvent.change(input, { target: { files: [file] } })
  fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

  expect(await screen.findByText('当前阶段耗时偏长')).toBeInTheDocument()
  expect(screen.getByText('深度分析')).toBeInTheDocument()
  expect(screen.getByText('21 / 50')).toBeInTheDocument()
  expect(screen.queryByText('任务失败')).not.toBeInTheDocument()
})
```

```tsx
it('renders real per-stage progress instead of fixed 50 or 75 percent', async () => {
  vi.mocked(client.getDemoSamples).mockResolvedValue([])
  vi.mocked(client.uploadPcap).mockResolvedValue({
    status: 'accepted',
    task_id: 'task-stage-progress',
    message: '任务已创建',
  })
  vi.mocked(client.getTaskStatus).mockResolvedValue({
    task_id: 'task-stage-progress',
    status: 'active',
    stage: 'svm_prefilter',
    progress: 31,
    overall_progress: 31,
    stage_progress: 12,
    stage_counters: { processed: 120, total: 950 },
    message: 'SVM 粗筛中',
    last_progress_at: '2026-04-20T14:21:00Z',
  })

  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: '检测工作台' }))
  const input = screen.getByLabelText('上传 Pcap 样本')
  const file = new File(['pcap'], 'progress.pcap', { type: 'application/octet-stream' })
  fireEvent.change(input, { target: { files: [file] } })
  fireEvent.click(screen.getByRole('button', { name: '提交检测任务' }))

  expect(await screen.findByText('12%')).toBeInTheDocument()
  expect(screen.getByText('120 / 950')).toBeInTheDocument()
})
```

- [ ] **Step 2: Run the frontend tests and verify the new expectations fail**

Run:

```bash
rtk proxy npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected: FAIL because the current UI only supports `flow_reconstruction / svm_filtering / llm_inference`, only shows one percentage, and treats non-`completed` non-`failed` states as generic processing.

- [ ] **Step 3: Expand the pipeline component to six stages with stage-level counters**

Update `console/frontend/src/components/PipelinePanel.tsx`:

```tsx
type PipelinePanelProps = {
  stage: PipelineStage
  progress: number
  stageProgress: number
  status: TaskStatus['status']
  counters: Record<string, number>
  message: string
}

const STAGES = [
  { id: 'packet_intake', label: '流量接入', detail: '仿真回放与流量读入推进。' },
  { id: 'flow_sketch', label: '轻量流归并', detail: '构建仅服务于粗筛的流草图。' },
  { id: 'svm_prefilter', label: 'SVM 粗筛', detail: '快速过滤明显正常流量。' },
  { id: 'windowed_reassembly', label: '窗口重组', detail: '将可疑流量封装为混合窗口。' },
  { id: 'deep_analysis', label: '深度分析', detail: '对窗口单元执行 Token 与 LLM 推理。' },
  { id: 'archive_report', label: '结果汇总', detail: '汇总威胁并完成归档与上报。' },
] as const

const counterText =
  counters.completed !== undefined && counters.total !== undefined
    ? `${counters.completed} / ${counters.total}`
    : counters.processed !== undefined && counters.total !== undefined
      ? `${counters.processed} / ${counters.total}`
      : null
```

- [ ] **Step 4: Update polling and stalled semantics in `App.tsx`**

Update the task polling section in `console/frontend/src/App.tsx`:

```tsx
setStage(status.stage)
setProgress(status.overall_progress ?? status.progress)
setTaskStatus(status.status)
setStageProgress(status.stage_progress ?? status.progress)
setStageCounters(status.stage_counters ?? {})
setMessage(status.message)

if (status.status === 'completed' || status.stage === 'completed') {
  ...
}

if (status.status === 'failed' || status.stage === 'failed') {
  ...
}

if (status.status === 'stalled') {
  setAppState('processing')
}
```

Also add matching state hooks:

```tsx
const [taskStatus, setTaskStatus] = useState<'active' | 'stalled' | 'failed' | 'completed'>('active')
const [stageProgress, setStageProgress] = useState(0)
const [stageCounters, setStageCounters] = useState<Record<string, number>>({})
```

- [ ] **Step 5: Align the overview chain with the new stage identifiers**

Update `console/frontend/src/components/WorkflowChain.tsx`:

```tsx
const STAGE_TO_ITEM_ID: Record<PipelineStage, string> = {
  pending: 'waiting',
  packet_intake: 'packet_intake',
  flow_sketch: 'flow_sketch',
  svm_prefilter: 'svm_prefilter',
  windowed_reassembly: 'windowed_reassembly',
  deep_analysis: 'deep_analysis',
  archive_report: 'archive_report',
  completed: 'archive',
  failed: 'failed',
}
```

- [ ] **Step 6: Run the focused frontend regression suite**

Run:

```bash
rtk proxy npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected: PASS with the new `stalled` copy, six-stage rendering, and real stage counter assertions.

- [ ] **Step 7: Commit the frontend workflow UI changes**

```bash
rtk git add console/frontend/src/types/api.ts console/frontend/src/components/PipelinePanel.tsx console/frontend/src/components/WorkflowChain.tsx console/frontend/src/App.tsx console/frontend/src/App.test.tsx
rtk git commit -m "feat: render real streaming workflow progress"
```

## Task 6: Run End-To-End Tinba Validation And Finalize Docs

**Files:**
- Modify: `docs/references/api_specs.md`
- Verify: `docker-compose.yml`, `docker-compose.dev.yml`

- [ ] **Step 1: Re-run the targeted Python and frontend test suites**

Run:

```bash
rtk proxy pytest /root/anxun/console/backend/tests/test_demo_samples.py -q
rtk proxy pytest /root/anxun/edge-agent/tests/test_pipeline_reporting.py /root/anxun/edge-agent/tests/test_windowing.py /root/anxun/edge-agent/tests/test_deep_analysis_scheduler.py -q
rtk proxy npm --prefix /root/anxun/console/frontend test -- --run App.test.tsx
```

Expected: All three command groups pass.

- [ ] **Step 2: Bring the development stack up fresh**

Run:

```bash
rtk ./scripts/dev-down.sh
rtk ./scripts/dev-up.sh -d
rtk docker compose -f docker-compose.yml -f docker-compose.dev.yml ps
```

Expected: `console`, `edge-agent`, `svm-filter-service`, and `central-edge-model-service` all report `Up` and healthy where health checks exist.

- [ ] **Step 3: Re-run a `Tinba.pcap` detection through the workspace**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"Tinba.pcap","edge_id":"edge1","broadcast_enabled":false,"broadcast_edge_ids":[]}'
```

Expected: JSON response with a new `task_id`.

- [ ] **Step 4: Poll the task until it reaches `completed` or `stalled`, and verify it never fake-fails**

Run:

```bash
rtk proxy bash -lc 'task_id=$(curl -s -X POST http://localhost:3000/api/detect-demo -H "Content-Type: application/json" -d "{\"sample_id\":\"Tinba.pcap\",\"edge_id\":\"edge1\",\"broadcast_enabled\":false,\"broadcast_edge_ids\":[]}" | python -c "import sys, json; print(json.load(sys.stdin)[\"task_id\"])"); for _ in $(seq 1 30); do curl -s "http://localhost:3000/api/status/$task_id"; echo; sleep 2; done'
```

Expected:

- No intermediate payload should report `status: "failed"` while `edge-agent` is still active
- `status` should be `active` or `stalled` during long deep-analysis periods
- `stage` should move through `flow_sketch`, `svm_prefilter`, `windowed_reassembly`, and `deep_analysis`
- `stage_progress` and `stage_counters` should change over time

- [ ] **Step 5: Verify the logs reflect a bounded pipeline instead of silent runaway work**

Run:

```bash
rtk docker compose -f docker-compose.yml -f docker-compose.dev.yml logs --tail=200 console edge-agent central-edge-model-service svm-filter-service
```

Expected:

- `console` should no longer log `Polling timeout: detection did not reach terminal state` for the Tinba task during ordinary long-running analysis
- `edge-agent` should log windowed reassembly and deep-analysis counters
- Model service logs may continue while the task is `active` or `stalled`, but that must now match the UI-visible lifecycle

- [ ] **Step 6: Commit any doc updates that were required during validation**

```bash
rtk git add docs/references/api_specs.md
rtk git commit -m "docs: document streaming workflow status contract"
```
