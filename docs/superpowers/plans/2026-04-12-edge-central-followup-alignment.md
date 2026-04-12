# Edge Central Follow-Up Alignment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the post-review alignment gaps by making central-to-edge action dispatch real, re-validating API/doc examples against actual response shapes, and upgrading governance checks so semantic drift fails tests instead of slipping through docs.

**Architecture:** Extend the existing `EdgeClient` from retrieval-only transport to retrieval + action dispatch, and let `ReviewLoop` emit follow-up edge actions as part of the case loop instead of only requesting context. Then tighten the API/docs examples around case review payloads and strengthen contract-governance tests so docs and runtime behavior stay aligned.

**Tech Stack:** Python 3.12, FastAPI, httpx, unittest/AsyncMock, Markdown docs, existing central-agent review-loop test fixtures

---

## File Structure

| File | Responsibility | Action |
| --- | --- | --- |
| `central-agent/app/edge_client.py` | Central-to-edge transport client | Add `dispatch_action(...)` support beside `request_context(...)` |
| `central-agent/app/review_loop.py` | Case-loop orchestration | Decide when to send `increase_observation` / `track_entity` and record the result |
| `central-agent/tests/test_review_loop.py` | Review-loop regression coverage | Add failing tests for action dispatch and timeline recording |
| `central-agent/tests/test_central_agent_api.py` | API-level integration behavior | Verify `review_case(...)` still returns stable payloads when follow-up actions happen |
| `docs/design-docs/architecture.md` | Architecture truth source | Align “investigation actions” wording to actual shipped loop behavior |
| `docs/references/api_specs.md` | Contract and example truth source | Re-audit case-detail / review examples and central-to-edge action wording |
| `central-agent/tests/test_contract_governance.py` | Doc/runtime drift protection | Upgrade from keyword presence checks to example-shape / behavior assertions |

---

### Task 1: Implement Central-To-Edge Action Dispatch In The Review Loop

**Files:**
- Modify: `central-agent/app/edge_client.py`
- Modify: `central-agent/app/review_loop.py`
- Test: `central-agent/tests/test_review_loop.py`
- Test: `central-agent/tests/test_central_agent_api.py`

- [ ] **Step 1: Write the failing review-loop tests**

Add these tests to `central-agent/tests/test_review_loop.py`:

```python
    async def test_review_requests_more_context_and_dispatches_increase_observation(self):
        store = FakeStore(
            event_edge_label="Botnet",
            edge_confidence=0.94,
            lightweight_evidence={"key_tokens": ["dns"]},
            available_levels=["summary_plus", "correlated_flows"],
        )
        edge_client = AsyncMock()
        edge_client.request_context.return_value = {
            "event_id": "event-001",
            "evidence_id": "evidence-001",
            "level": "summary_plus",
            "payload": {"summary": {"packet_count": 8}},
        }
        edge_client.dispatch_action.return_value = {
            "status": "accepted",
            "action_type": "increase_observation",
            "case_id": "case-001",
            "event_id": "event-001",
            "tracking_ttl_seconds": 900,
        }
        loop = ReviewLoop(store=store, llm_client=AsyncMock(), edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "request_more_context")
        edge_client.request_context.assert_awaited_once()
        edge_client.dispatch_action.assert_awaited_once()
        self.assertEqual(store.timeline[-1]["entry_type"], "edge_action_dispatched")

    async def test_review_dispatches_track_entity_after_high_confidence_resolution(self):
        store = FakeStore(
            event_edge_label="Botnet",
            available_levels=["summary_plus"],
            lightweight_evidence={
                "key_tokens": ["dns", "txt"],
                "protocol_anomalies": ["beaconing"],
            },
        )
        store._events[0]["event"]["flow_summary"] = {"dst_ip": "203.0.113.8"}
        store._events[0]["event"]["retrieval_handle"]["supports_followup_tracking"] = True
        llm_client = AsyncMock()
        llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "C2",
                    "confidence": 0.93,
                    "reason": "Cross-edge behavior matches C2 beaconing.",
                },
            }
        )
        edge_client = AsyncMock()
        edge_client.dispatch_action.return_value = {
            "status": "accepted",
            "action_type": "track_entity",
            "case_id": "case-001",
            "event_id": "event-001",
            "tracked_entity": "203.0.113.8",
        }
        loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=edge_client)

        result = await loop.review_case("case-001")

        self.assertEqual(result["decision"], "correct")
        edge_client.dispatch_action.assert_awaited_once()
        self.assertEqual(store.timeline[-1]["entry_type"], "edge_action_dispatched")
```

- [ ] **Step 2: Run the targeted tests to verify failure**

Run:

```bash
cd central-agent && /root/anxun/.venv/bin/python -m pytest tests/test_review_loop.py -q
```

Expected:
- failure because `EdgeClient` has no `dispatch_action(...)`
- failure because `ReviewLoop` never records `edge_action_dispatched`

- [ ] **Step 3: Add `dispatch_action(...)` to `EdgeClient`**

Update `central-agent/app/edge_client.py` with a POST path alongside retrieval:

```python
    async def dispatch_action(
        self,
        *,
        edge_id: str,
        action_type: str,
        case_id: str,
        event_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        safe_edge_id = self._validate_edge_id(edge_id)
        safe_action_type = self._validate_token(action_type, field_name="action_type")
        safe_case_id = self._validate_token(case_id, field_name="case_id")
        safe_event_id = self._validate_token(event_id, field_name="event_id")

        base_url = self.edge_url_map.get(safe_edge_id)
        if not base_url:
            raise HTTPException(
                status_code=400,
                detail={
                    "error_code": "EDGE_CONTEXT_UNMAPPED_EDGE",
                    "message": f"edge_id `{safe_edge_id}` is not mapped in EDGE_CONTEXT_URL_MAP.",
                },
            )

        body = {
            "action_type": safe_action_type,
            "case_id": safe_case_id,
            "event_id": safe_event_id,
            **(payload or {}),
        }
        return await self._post_json(f"{base_url}/api/v1/actions", json_body=body, edge_id=safe_edge_id)
```

Also factor `_fetch_json(...)` into method names that make sense for both verbs:

```python
    async def _post_json(self, url: str, *, json_body: dict[str, Any], edge_id: str) -> Any:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(url, json=json_body)
            response.raise_for_status()
            return response.json()
```

- [ ] **Step 4: Wire follow-up actions into `ReviewLoop`**

Update `central-agent/app/review_loop.py`:

```python
        if (
            retrieval_ready
            and not context_already_pending
            and self._should_request_context(
                edge_label=edge_label,
                event_payload=event_payload,
            )
        ):
            context = await self._request_more_context(...)
            await self._dispatch_edge_action(
                case_id=case_id,
                primary_event=primary_event,
                action_type="increase_observation",
                payload={},
            )
            return {
                "case_id": case_id,
                "decision": "request_more_context",
                "context": context,
            }
```

Add a helper that records the dispatch on the case timeline:

```python
    async def _dispatch_edge_action(
        self,
        *,
        case_id: str,
        primary_event: dict[str, Any],
        action_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        response = await self.edge_client.dispatch_action(
            edge_id=primary_event["edge_id"],
            action_type=action_type,
            case_id=case_id,
            event_id=primary_event["event_id"],
            payload=payload,
        )
        self.store.append_timeline_entry(
            case_id,
            "edge_action_dispatched",
            {
                "action_type": action_type,
                "edge_id": primary_event["edge_id"],
                "event_id": primary_event["event_id"],
                "response": response,
            },
        )
        return response
```

After resolution, dispatch `track_entity` only when the retrieval handle explicitly allows it and a target entity is available:

```python
        followup_entity = self._tracking_entity(primary_event)
        if followup_entity and retrieval_handle.get("supports_followup_tracking"):
            await self._dispatch_edge_action(
                case_id=case_id,
                primary_event=primary_event,
                action_type="track_entity",
                payload={"entity": followup_entity},
            )
```

- [ ] **Step 5: Verify the targeted tests now pass**

Run:

```bash
cd central-agent && /root/anxun/.venv/bin/python -m pytest tests/test_review_loop.py tests/test_central_agent_api.py -q
```

Expected:
- all review-loop and API tests pass
- no regression in `review_case(...)` response shape

- [ ] **Step 6: Commit Task 1**

```bash
git add central-agent/app/edge_client.py central-agent/app/review_loop.py central-agent/tests/test_review_loop.py central-agent/tests/test_central_agent_api.py
git commit -m "feat: add central to edge follow-up actions"
```

---

### Task 2: Re-Audit And Sync Case Review Docs To Runtime Truth

**Files:**
- Modify: `docs/design-docs/architecture.md`
- Modify: `docs/references/api_specs.md`

- [ ] **Step 1: Write the failing doc audit**

Run:

```bash
rtk rg -n "investigation / observation actions|request_more_context|resolution_reason|edge_action_dispatched" \
  docs/design-docs/architecture.md \
  docs/references/api_specs.md
```

Expected:
- docs mention central-to-edge actions, but do not yet explain when the review loop dispatches them
- case-detail examples are not yet audited against the final runtime payloads after Task 1

- [ ] **Step 2: Update architecture wording to match shipped loop behavior**

Apply these edits in `docs/design-docs/architecture.md`:

```md
- `triage`
  - 决定 `confirm / correct / request_more_context`
- `investigation`
  - 调 edge retrieval，并在需要时下发 `increase_observation` / `track_entity`
```

```md
### 8.2 central-agent case state

当前已落地：

- `new`
- `resolved`

当前通过 `case_timeline` 补充案件推进语义，例如：

- `event_ingested`
- `context_requested`
- `edge_action_dispatched`
- `case_reviewed`
```

- [ ] **Step 3: Update API examples to reflect actual shapes**

Revise `docs/references/api_specs.md` so the examples match runtime behavior:

```json
{
  "review": {
    "decision": "request_more_context",
    "reason": "edge_signal_low",
    "level": "summary_plus"
  }
}
```

Add a resolved-case example whose stored review payload uses `resolution_reason`:

```json
{
  "timeline": [
    {
      "entry_type": "case_reviewed",
      "payload": {
        "decision": "correct",
        "final_label": "C2",
        "final_confidence": 0.93,
        "resolution_reason": "Cross-edge signals indicate coordinated beaconing."
      }
    }
  ]
}
```

Document action dispatch as a central-to-edge runtime path rather than a generic capability:

```md
central-agent -> edge-agent
  GET /api/v1/events/{event_id}/context
  POST /api/v1/actions   (由 review / investigation loop 按需触发)
```

- [ ] **Step 4: Re-run the doc audit**

Run:

```bash
rtk rg -n "edge_action_dispatched|resolution_reason|POST /api/v1/actions   \\(由 review / investigation loop 按需触发\\)" \
  docs/design-docs/architecture.md \
  docs/references/api_specs.md
```

Expected:
- all three concepts are present in the updated docs

- [ ] **Step 5: Commit Task 2**

```bash
git add docs/design-docs/architecture.md docs/references/api_specs.md
git commit -m "docs: align edge central review examples"
```

---

### Task 3: Strengthen Governance Checks Against Semantic Drift

**Files:**
- Modify: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Write the failing semantic-governance tests**

Add stronger assertions to `central-agent/tests/test_contract_governance.py`:

```python
    def test_api_spec_case_detail_example_uses_runtime_review_shapes(self):
        text = (DOCS_DIR / "references" / "api_specs.md").read_text(encoding="utf-8")

        self.assertIn('"decision": "request_more_context"', text)
        self.assertIn('"reason": "edge_signal_low"', text)
        self.assertIn('"resolution_reason": "Cross-edge signals indicate coordinated beaconing."', text)

    def test_docs_only_claim_action_dispatch_when_review_loop_supports_it(self):
        edge_client_text = (CENTRAL_APP_DIR / "edge_client.py").read_text(encoding="utf-8")
        review_loop_text = (CENTRAL_APP_DIR / "review_loop.py").read_text(encoding="utf-8")
        api_text = (DOCS_DIR / "references" / "api_specs.md").read_text(encoding="utf-8")

        self.assertIn("dispatch_action", edge_client_text)
        self.assertIn("edge_action_dispatched", review_loop_text)
        self.assertIn("/api/v1/actions", api_text)
```

- [ ] **Step 2: Run governance tests to verify failure**

Run:

```bash
cd central-agent && /root/anxun/.venv/bin/python -m pytest tests/test_contract_governance.py -q
```

Expected:
- failure before the new runtime/doc alignment is in place

- [ ] **Step 3: Implement the minimal governance updates**

Keep the existing keyword checks, then add:

```python
        self.assertIn("edge_action_dispatched", lowered)
```

and the two new semantic tests from Step 1 so drift is caught through both docs and code.

- [ ] **Step 4: Run the full central-agent test suite**

Run:

```bash
cd central-agent && /root/anxun/.venv/bin/python -m pytest tests -q
```

Expected:
- all tests pass
- governance coverage now fails if docs overstate action support or drift from runtime field names

- [ ] **Step 5: Commit Task 3**

```bash
git add central-agent/tests/test_contract_governance.py
git commit -m "test: strengthen edge central governance checks"
```

---

## Self-Review Checklist

- [ ] Task 1 makes central-to-edge action dispatch real rather than only documented.
- [ ] Task 2 aligns both `request_more_context` and resolved-case examples with runtime payload shapes.
- [ ] Task 3 turns doc governance into semantic drift protection, not keyword-only checking.
- [ ] Every task has exact files, commands, and verification steps.
- [ ] The plan does not start training work; it only closes review-loop / doc / governance gaps.
