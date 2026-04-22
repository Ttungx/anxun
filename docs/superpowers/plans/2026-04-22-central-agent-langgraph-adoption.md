# Central-Agent LangGraph Adoption Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Introduce LangGraph as an optional review runtime for `central-agent` case review flows while preserving the current API contract, SQLite business truth, and console compatibility.

**Architecture:** Keep `ReportStore` and existing API schemas as the business source of truth. Add a LangGraph-backed `CaseReviewRuntime` behind a feature flag, persist graph execution in a separate SQLite checkpointer, and migrate only `POST /api/v1/cases/{case_id}/review` in phase 1.

**Tech Stack:** Python 3.10, FastAPI, SQLite, `langgraph`, `langgraph-checkpoint-sqlite`, `unittest`

---

## File Map

### New files

- `central-agent/app/review_runtime.py`
  - Runtime selection and shared review interface.
- `central-agent/app/workflows/__init__.py`
  - Workflow package marker.
- `central-agent/app/workflows/review_state.py`
  - Typed state shape for LangGraph review execution.
- `central-agent/app/workflows/review_nodes.py`
  - Pure workflow node functions that adapt `ReportStore`, `ExternalLLMClient`, and `EdgeClient`.
- `central-agent/app/workflows/review_graph.py`
  - Graph construction and compiled workflow runtime.
- `central-agent/tests/test_review_graph.py`
  - Node routing, persistence wiring, and runtime parity tests.

### Modified files

- `central-agent/requirements.txt`
  - Add LangGraph runtime dependencies.
- `central-agent/.env.example`
  - Add runtime switch and checkpoint DB path.
- `central-agent/app/main.py`
  - Replace direct `ReviewLoop` call with runtime abstraction.
- `central-agent/app/review_loop.py`
  - Keep as `legacy` runtime; optionally extract reusable normalization helpers.
- `central-agent/tests/test_central_agent_api.py`
  - Add review endpoint coverage for `legacy` and `langgraph` runtimes.
- `central-agent/tests/test_bootstrap.py`
  - Verify bootstrapping with new env vars.
- `docs/references/deployment.md`
  - Document new env vars and rollout path.
- `docs/references/api_specs.md`
  - Clarify that review runtime is implementation detail, API contract unchanged.
- `docs/design-docs/architecture.md`
  - Clarify central-agent review runtime remains within central cognition plane.

## Task 1: Add Dependencies and Runtime Configuration

**Files:**
- Modify: `central-agent/requirements.txt`
- Modify: `central-agent/.env.example`
- Test: `central-agent/tests/test_bootstrap.py`

- [ ] **Step 1: Write the failing bootstrap test for new config**

```python
def test_module_imports_with_langgraph_runtime_env(self):
    os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
    os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = str(
        Path(self.tmpdir.name) / "central-agent-review-checkpoints.db"
    )
    module = importlib.import_module("app.main")
    self.assertTrue(hasattr(module, "app"))
```

- [ ] **Step 2: Run test to verify current code does not cover the new env contract**

Run: `rtk python -m unittest central-agent.tests.test_bootstrap.CentralAgentBootstrapTests.test_module_imports_with_langgraph_runtime_env -v`

Expected: FAIL because the new test does not exist yet.

- [ ] **Step 3: Add minimal dependency and env scaffolding**

```text
# central-agent/requirements.txt
fastapi==0.109.0
uvicorn[standard]==0.27.0
pydantic==2.5.3
httpx==0.26.0
langgraph==1.1.6
langgraph-checkpoint-sqlite==3.0.3
```

```text
# central-agent/.env.example
EXTERNAL_LLM_BASE_URL=
EXTERNAL_LLM_API_KEY=
EXTERNAL_LLM_MODEL=gpt-4o-mini
EXTERNAL_LLM_TIMEOUT_SECONDS=45
CENTRAL_AGENT_DB_PATH=/app/data/central-agent.db
CENTRAL_AGENT_REVIEW_RUNTIME=legacy
CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH=/app/data/central-agent-review-checkpoints.db
```

- [ ] **Step 4: Add the bootstrap test and make it pass**

```python
def test_module_imports_with_langgraph_runtime_env(self):
    os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
    os.environ["CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH"] = str(
        Path(self.tmpdir.name) / "central-agent-review-checkpoints.db"
    )
    module = importlib.import_module("app.main")
    self.assertTrue(hasattr(module, "app"))
```

- [ ] **Step 5: Run focused bootstrap tests**

Run: `rtk python -m unittest central-agent.tests.test_bootstrap -v`

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
rtk git add central-agent/requirements.txt central-agent/.env.example central-agent/tests/test_bootstrap.py
rtk git commit -m "feat: add central-agent langgraph runtime config"
```

## Task 2: Introduce Review Runtime Abstraction

**Files:**
- Create: `central-agent/app/review_runtime.py`
- Modify: `central-agent/app/main.py`
- Test: `central-agent/tests/test_central_agent_api.py`

- [ ] **Step 1: Write the failing API-level runtime selection test**

```python
async def test_review_case_uses_langgraph_runtime_when_enabled(self):
    os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
    with patch("app.main.get_review_runtime") as runtime_factory:
        runtime = AsyncMock()
        runtime.review_case.return_value = {
            "case_id": "case-001",
            "decision": "confirm",
            "final_label": "Botnet",
            "final_confidence": 0.91,
            "reason": "matched",
            "context": {"review_scope": "single_edge"},
        }
        runtime_factory.return_value = runtime
        reviewed = await self.main.review_case("case-001")
        self.assertEqual(reviewed.decision, "confirm")
        runtime.review_case.assert_awaited_once_with("case-001")
```

- [ ] **Step 2: Run the focused API test**

Run: `rtk python -m unittest central-agent.tests.test_central_agent_api -v`

Expected: FAIL because `get_review_runtime` does not exist yet.

- [ ] **Step 3: Create the runtime abstraction**

```python
# central-agent/app/review_runtime.py
from __future__ import annotations

from dataclasses import dataclass
import os

from .review_loop import ReviewLoop


@dataclass
class ReviewRuntime:
    review_case: object


def resolve_review_runtime_name() -> str:
    value = os.getenv("CENTRAL_AGENT_REVIEW_RUNTIME", "legacy").strip().lower()
    return value or "legacy"


def build_legacy_runtime(*, store, llm_client, edge_client) -> ReviewLoop:
    return ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)
```

- [ ] **Step 4: Wire `app/main.py` through the abstraction**

```python
def get_review_runtime():
    runtime_name = resolve_review_runtime_name()
    if runtime_name == "legacy":
        return build_legacy_runtime(store=store, llm_client=llm_client, edge_client=edge_client)
    return build_langgraph_runtime(store=store, llm_client=llm_client, edge_client=edge_client)


@app.post("/api/v1/cases/{case_id}/review", response_model=CaseReviewResponse)
async def review_case(case_id: str) -> CaseReviewResponse:
    result = await get_review_runtime().review_case(case_id)
    return CaseReviewResponse(**result)
```

- [ ] **Step 5: Run focused API tests**

Run: `rtk python -m unittest central-agent.tests.test_central_agent_api -v`

Expected: PASS for runtime selection coverage; unrelated LangGraph wiring may still be pending.

- [ ] **Step 6: Commit**

Run:

```bash
rtk git add central-agent/app/review_runtime.py central-agent/app/main.py central-agent/tests/test_central_agent_api.py
rtk git commit -m "refactor: add central-agent review runtime abstraction"
```

## Task 3: Add LangGraph Review State and Node Adapters

**Files:**
- Create: `central-agent/app/workflows/__init__.py`
- Create: `central-agent/app/workflows/review_state.py`
- Create: `central-agent/app/workflows/review_nodes.py`
- Test: `central-agent/tests/test_review_graph.py`

- [ ] **Step 1: Write failing node tests for the new workflow layer**

```python
class ReviewGraphNodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_load_case_snapshot_populates_case_event_and_correlation(self):
        state = {"case_id": "case-001"}
        updated = await load_case_snapshot(state, deps)
        self.assertEqual(updated["case_snapshot"]["case_id"], "case-001")
        self.assertTrue(updated["events"])

    async def test_evaluate_context_need_routes_to_request_context(self):
        state = {
            "edge_label": "Unknown",
            "retrieval_ready": True,
            "context_pending": False,
        }
        updated = evaluate_context_need(state, deps)
        self.assertEqual(updated["decision"], "request_more_context")
```

- [ ] **Step 2: Run the new workflow test module**

Run: `rtk python -m unittest central-agent.tests.test_review_graph -v`

Expected: FAIL because the module and node functions do not exist.

- [ ] **Step 3: Create the state model**

```python
# central-agent/app/workflows/review_state.py
from __future__ import annotations

from typing import Any, TypedDict


class ReviewGraphState(TypedDict, total=False):
    case_id: str
    decision: str
    case_snapshot: dict[str, Any]
    events: list[dict[str, Any]]
    correlation: dict[str, Any]
    primary_event: dict[str, Any]
    edge_label: str
    retrieval_ready: bool
    context_pending: bool
    retrieved_context: dict[str, Any]
    llm_result: dict[str, Any]
    final_review: dict[str, Any]
    pending_edge_action: dict[str, Any]
```

- [ ] **Step 4: Create minimal node adapters**

```python
async def load_case_snapshot(state: ReviewGraphState, deps: WorkflowDeps) -> ReviewGraphState:
    case_id = state["case_id"]
    case = deps.store.get_case(case_id)
    events = deps.store.list_case_events(case_id)
    correlation = deps.store.build_correlation_summary(case_id)
    primary_event = events[0]
    edge_assessment = primary_event.get("event", {}).get("edge_assessment", {})
    retrieval_handle = primary_event.get("event", {}).get("retrieval_handle", {})
    return {
        "case_snapshot": case,
        "events": events,
        "correlation": correlation,
        "primary_event": primary_event,
        "edge_label": str(edge_assessment.get("edge_label", "Unknown")),
        "retrieval_ready": bool(retrieval_handle.get("evidence_id")) and bool(retrieval_handle.get("available_levels")),
    }
```

- [ ] **Step 5: Run node tests**

Run: `rtk python -m unittest central-agent.tests.test_review_graph -v`

Expected: PASS for node-level tests.

- [ ] **Step 6: Commit**

Run:

```bash
rtk git add central-agent/app/workflows/__init__.py central-agent/app/workflows/review_state.py central-agent/app/workflows/review_nodes.py central-agent/tests/test_review_graph.py
rtk git commit -m "feat: add central-agent review graph state and nodes"
```

## Task 4: Build the LangGraph Review Runtime with SQLite Checkpointing

**Files:**
- Create: `central-agent/app/workflows/review_graph.py`
- Modify: `central-agent/app/review_runtime.py`
- Test: `central-agent/tests/test_review_graph.py`

- [ ] **Step 1: Write the failing runtime parity test**

```python
async def test_langgraph_runtime_matches_legacy_request_more_context_shape(self):
    runtime = build_langgraph_runtime(store=store, llm_client=llm_client, edge_client=edge_client)
    result = await runtime.review_case("case-001")
    self.assertEqual(result["decision"], "request_more_context")
    self.assertIn("context", result)
```

- [ ] **Step 2: Run the workflow tests**

Run: `rtk python -m unittest central-agent.tests.test_review_graph -v`

Expected: FAIL because `build_langgraph_runtime` does not exist.

- [ ] **Step 3: Create the compiled graph**

```python
# central-agent/app/workflows/review_graph.py
from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


def build_review_graph(deps: WorkflowDeps, checkpointer):
    graph = StateGraph(ReviewGraphState)
    graph.add_node("load_case_snapshot", lambda state: load_case_snapshot(state, deps))
    graph.add_node("evaluate_context_need", lambda state: evaluate_context_need(state, deps))
    graph.add_node("request_context", lambda state: request_context(state, deps))
    graph.add_node("review_with_llm", lambda state: review_with_llm(state, deps))
    graph.add_node("persist_resolution", lambda state: persist_resolution(state, deps))
    graph.add_node("dispatch_followup_action", lambda state: dispatch_followup_action(state, deps))
    graph.add_node("build_api_response", build_api_response)
    graph.add_edge(START, "load_case_snapshot")
    graph.add_edge("load_case_snapshot", "evaluate_context_need")
    graph.add_conditional_edges("evaluate_context_need", route_after_context_check)
    graph.add_edge("request_context", "build_api_response")
    graph.add_edge("review_with_llm", "persist_resolution")
    graph.add_edge("persist_resolution", "dispatch_followup_action")
    graph.add_edge("dispatch_followup_action", "build_api_response")
    graph.add_edge("build_api_response", END)
    return graph.compile(checkpointer=checkpointer)
```

- [ ] **Step 4: Add the LangGraph runtime wrapper**

```python
class LangGraphReviewRuntime:
    def __init__(self, *, workflow, thread_prefix: str = "case-review") -> None:
        self.workflow = workflow
        self.thread_prefix = thread_prefix

    async def review_case(self, case_id: str) -> dict[str, Any]:
        config = {"configurable": {"thread_id": f"{self.thread_prefix}:{case_id}"}}
        result = await self.workflow.ainvoke({"case_id": case_id}, config=config)
        return result["final_review"]
```

- [ ] **Step 5: Use a dedicated checkpoint DB path**

```python
checkpoint_db_path = os.getenv(
    "CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH",
    "/app/data/central-agent-review-checkpoints.db",
)
checkpointer = AsyncSqliteSaver.from_conn_string(checkpoint_db_path)
```

- [ ] **Step 6: Run workflow tests**

Run: `rtk python -m unittest central-agent.tests.test_review_graph -v`

Expected: PASS.

- [ ] **Step 7: Commit**

Run:

```bash
rtk git add central-agent/app/workflows/review_graph.py central-agent/app/review_runtime.py central-agent/tests/test_review_graph.py
rtk git commit -m "feat: add langgraph-backed central-agent review runtime"
```

## Task 5: Preserve API and Business Contract Compatibility

**Files:**
- Modify: `central-agent/tests/test_central_agent_api.py`
- Modify: `central-agent/tests/test_review_loop.py`
- Modify: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Add runtime parity assertions**

```python
async def test_review_case_langgraph_runtime_preserves_response_contract(self):
    os.environ["CENTRAL_AGENT_REVIEW_RUNTIME"] = "langgraph"
    reviewed = await self.main.review_case(created.case_id)
    self.assertIn(reviewed.decision, {"confirm", "correct", "request_more_context"})
    self.assertEqual(reviewed.case_id, created.case_id)
```

- [ ] **Step 2: Add timeline compatibility checks**

```python
self.assertEqual(detail.timeline[-1]["entry_type"], "edge_action_dispatched")
self.assertIn(detail.review["decision"], {"request_more_context", "confirm", "correct"})
```

- [ ] **Step 3: Run contract and API suites**

Run:

```bash
rtk python -m unittest central-agent.tests.test_central_agent_api -v
rtk python -m unittest central-agent.tests.test_contract_governance -v
```

Expected: PASS.

- [ ] **Step 4: Commit**

Run:

```bash
rtk git add central-agent/tests/test_central_agent_api.py central-agent/tests/test_review_loop.py central-agent/tests/test_contract_governance.py
rtk git commit -m "test: lock central-agent langgraph review contract compatibility"
```

## Task 6: Document Rollout, Limits, and Recovery

**Files:**
- Modify: `docs/design-docs/architecture.md`
- Modify: `docs/references/api_specs.md`
- Modify: `docs/references/deployment.md`

- [ ] **Step 1: Update architecture wording**

```markdown
- `central-agent` review runtime may be implemented by `legacy` imperative logic or a LangGraph workflow.
- This runtime choice is internal to central cognition plane and does not alter the edge/cloud contract.
```

- [ ] **Step 2: Update deployment guide**

```markdown
| `CENTRAL_AGENT_REVIEW_RUNTIME` | `legacy` | `legacy` or `langgraph` |
| `CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH` | `/app/data/central-agent-review-checkpoints.db` | LangGraph checkpoint SQLite path |
```

- [ ] **Step 3: Update API spec**

```markdown
`POST /api/v1/cases/{case_id}/review` keeps the same response contract regardless of the internal review runtime.
```

- [ ] **Step 4: Run governance tests after doc updates**

Run: `rtk python -m unittest central-agent.tests.test_contract_governance -v`

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
rtk git add docs/design-docs/architecture.md docs/references/api_specs.md docs/references/deployment.md
rtk git commit -m "docs: add central-agent langgraph review runtime guidance"
```

## Task 7: Full Verification and Rollout Readiness

**Files:**
- Verify only

- [ ] **Step 1: Run the complete central-agent test suite**

Run: `rtk python -m unittest discover -s central-agent/tests -v`

Expected: PASS.

- [ ] **Step 2: Verify import and dependency health**

Run:

```bash
rtk python - <<'PY'
import importlib
for module_name in [
    "app.main",
    "app.review_runtime",
    "app.workflows.review_graph",
    "langgraph",
]:
    importlib.import_module(module_name)
print("central-agent langgraph import smoke test passed")
PY
```

Expected: prints `central-agent langgraph import smoke test passed`.

- [ ] **Step 3: Record rollout checklist**

```text
- Default runtime remains `legacy`
- Enable `langgraph` only in dev first
- Compare review responses for the same seeded cases
- Keep checkpoint DB separate from business DB
- Roll back by setting `CENTRAL_AGENT_REVIEW_RUNTIME=legacy`
```

- [ ] **Step 4: Commit final integration changes**

Run:

```bash
rtk git add central-agent docs
rtk git commit -m "feat: add optional langgraph review runtime for central-agent"
```

## Self-Review

### Spec Coverage

- “为什么引入 LangGraph 更适合”:
  - Covered by Tasks 2-4 through runtime abstraction, state graph, and checkpoint integration.
- “保持 API / console 兼容”:
  - Covered by Tasks 2 and 5.
- “保留 SQLite 业务真源”:
  - Covered by Task 4 design and Task 5 compatibility tests.
- “补充文档与 rollout”:
  - Covered by Task 6 and Task 7.

### Placeholder Scan

- Remaining placeholders that must be concretized during execution:
  - None.
- No task says “implement later” or “TBD” without an execution instruction.

### Type Consistency

- Runtime name is consistently `CENTRAL_AGENT_REVIEW_RUNTIME`.
- Checkpoint path is consistently `CENTRAL_AGENT_REVIEW_CHECKPOINT_DB_PATH`.
- New runtime wrapper method is consistently `review_case(case_id: str)`.

## Rollout Notes

- Do not migrate `analyze_edge` or `analyze_network` in this plan.
- Do not add front-end approval UI in this plan.
- Do not move business truth out of `ReportStore`.
- Because LangGraph checkpoint backends have had recent security advisories, keep the checkpoint database local to the container/host, do not expose it over the network, and re-run dependency audit before shipping beyond dev.
