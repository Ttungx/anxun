# Phase 2 WP-9 Multi-Edge Integration Validation and Governance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a repeatable multi-edge validation path that proves Phase 2 can ingest multi-edge data, create and review shared cases, run manual network analysis, and keep forbidden payload-like fields out of the cloud-side contract.

**Architecture:** Reuse the existing service-level unittest suites as the primary validation surface instead of inventing a second harness. Extend `central-agent` tests to lock multi-edge ingest, review, and governance behavior, extend `console/backend` tests to lock the control-plane mapping of that behavior, then update the operator docs and phase-tracking docs so TD-012 can be closed with one documented validation sequence.

**Tech Stack:** Python `unittest`, FastAPI in-process APIs, existing central-agent and console backend test suites, Markdown docs

---

### Task 1: Lock the `central-agent` multi-edge validation path

**Files:**
- Modify: `central-agent/tests/test_central_agent_api.py`
- Modify: `central-agent/tests/test_contract_governance.py`
- Modify: `central-agent/app/main.py`
- Modify: `central-agent/app/storage.py`
- Test: `central-agent/tests/test_central_agent_api.py`
- Test: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Add the failing multi-edge case and network validation tests**

```python
# central-agent/tests/test_central_agent_api.py

def test_multi_edge_case_review_round_trip_preserves_case_scope(self):
    async def run_test():
        first = build_event_payload("edge1", "event-401")
        created = await self.main.create_event(self.main.EventPackageIn(**first))

        second = build_event_payload("edge2", "event-402")
        second["case_id"] = created.case_id
        second["event"]["lightweight_evidence"] = {
            "key_tokens": ["dns", "txt", "peer-edge"],
        }
        await self.main.create_event(self.main.EventPackageIn(**second))

        self.main.llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case-multi-edge",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.91,
                    "reason": "Multi-edge evidence still supports the original label.",
                },
            }
        )

        reviewed = await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)

        self.assertEqual(reviewed.decision, "confirm")
        self.assertEqual(sorted(detail.edge_ids), ["edge1", "edge2"])
        self.assertEqual(detail.correlation_summary["edge_count"], 2)
        self.assertEqual(detail.correlation_summary["event_count"], 2)
        self.assertEqual(detail.review["decision"], "confirm")

    import asyncio

    asyncio.run(run_test())


def test_network_analyze_scopes_requested_edge_ids_only(self):
    async def run_test():
        await self.main.create_report(
            self.main.EdgeReportIn(**build_report_payload("edge1", "report-401"))
        )
        await self.main.create_report(
            self.main.EdgeReportIn(**build_report_payload("edge2", "report-402"))
        )
        await self.main.create_report(
            self.main.EdgeReportIn(**build_report_payload("edge3", "report-403"))
        )

        self.main.llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-network-scope",
                "model": "mock-network-model",
                "analysis": {
                    "summary": "network summary",
                    "findings": ["cross-edge pattern"],
                    "recommended_actions": ["focus on edge1 and edge3"],
                    "confidence_notes": "moderate confidence",
                },
            }
        )

        analysis = await self.main.analyze_network(
            self.main.NetworkAnalyzeRequest(edge_ids=["edge1", "edge3"], max_reports_per_edge=1)
        )

        self.assertEqual(analysis.scope, "network")
        self.assertEqual(analysis.edge_ids, ["edge1", "edge3"])
        self.assertEqual(analysis.analyzed_report_count, 2)

    import asyncio

    asyncio.run(run_test())
```

- [ ] **Step 2: Add the failing governance regression for an event that joins an existing case**

```python
# central-agent/tests/test_contract_governance.py

def test_event_package_with_case_id_still_rejects_forbidden_payload_like_fields(self):
    payload = build_event_package_payload()
    payload["edge_id"] = "edge2"
    payload["event_id"] = "event-contract-002"
    payload["flow_id"] = "flow-contract-002"
    payload["session_id"] = "session-contract-002"
    payload["case_id"] = "case-shared-001"
    payload["event"]["identity"].update(
        {
            "event_id": "event-contract-002",
            "edge_id": "edge2",
            "flow_id": "flow-contract-002",
            "session_id": "session-contract-002",
        }
    )
    payload["event"]["local_context"]["payload_hex"] = "deadbeef"

    with self.assertRaises(ValueError):
        EventPackageIn(**payload)
```

- [ ] **Step 3: Run the targeted `central-agent` tests and confirm they fail first**

Run: `rtk python3 -m unittest central-agent.tests.test_central_agent_api.CentralAgentApiTests.test_multi_edge_case_review_round_trip_preserves_case_scope central-agent.tests.test_central_agent_api.CentralAgentApiTests.test_network_analyze_scopes_requested_edge_ids_only central-agent.tests.test_contract_governance.ContractGovernanceTests.test_event_package_with_case_id_still_rejects_forbidden_payload_like_fields -v`
Expected: at least one FAIL showing the repo is missing one or more of the multi-edge validation guarantees before this task is implemented.

- [ ] **Step 4: Align the central API output with the new validation expectations**

```python
# central-agent/app/storage.py

def build_correlation_summary(self, case_id: str) -> dict[str, Any]:
    events = self.list_case_events(case_id)
    edge_ids = sorted({event["edge_id"] for event in events})
    label_counts: dict[str, int] = {}
    for event in events:
        edge_assessment = event.get("event", {}).get("edge_assessment", {})
        label = edge_assessment.get("edge_label")
        if not isinstance(label, str) or not label.strip():
            label = "Unknown"
        normalized_label = label.strip()
        label_counts[normalized_label] = label_counts.get(normalized_label, 0) + 1
    return {
        "case_id": case_id,
        "event_count": len(events),
        "edge_count": len(edge_ids),
        "edge_ids": edge_ids,
        "label_counts": label_counts,
    }


# central-agent/app/main.py
@app.post("/api/v1/network/analyze", response_model=AnalysisResponse)
async def analyze_network(request: NetworkAnalyzeRequest) -> AnalysisResponse:
    report_map = store.network_reports(
        edge_ids=request.edge_ids or None,
        max_reports_per_edge=request.max_reports_per_edge,
    )
    ...
    return AnalysisResponse(
        analysis_id=str(uuid4()),
        scope="network",
        edge_ids=sorted(report_map.keys()),
        analyzed_report_count=len(flattened_reports),
        provider_response_id=llm_result["provider_response_id"],
        model=llm_result["model"],
        analysis=llm_result["analysis"],
        source_reports=_source_refs(flattened_reports),
    )
```

- [ ] **Step 5: Re-run the full `central-agent` validation suites**

Run: `rtk python3 -m unittest central-agent.tests.test_central_agent_api central-agent.tests.test_contract_governance -v`
Expected: PASS, including the new multi-edge ingest/review/network checks and the governance regression.

- [ ] **Step 6: Commit the `central-agent` validation slice**

```bash
rtk git add central-agent/tests/test_central_agent_api.py central-agent/tests/test_contract_governance.py central-agent/app/main.py central-agent/app/storage.py
rtk git commit -m "test(wp9): lock multi-edge central validation"
```

### Task 2: Lock the `console/backend` control-plane mapping for multi-edge validation

**Files:**
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/app/main.py`
- Test: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Add the failing backend control-plane tests**

```python
# console/backend/tests/test_control_plane.py

def test_network_analyze_filters_edge_cards_to_selected_edge_ids(self):
    client = central_client.CentralAgentClient("http://central-agent:8003", logging.getLogger("test"))

    analysis_payload = {
        "analysis_id": "network-analysis-401",
        "edge_ids": ["edge1", "edge3"],
        "analysis": {
            "summary": "network summary",
            "recommended_actions": ["focus on edge1 and edge3"],
        },
    }
    edge_inventory_payload = {
        "edges": [
            {"edge_id": "edge1"},
            {"edge_id": "edge2"},
            {"edge_id": "edge3"},
        ]
    }

    with patch.object(client, "_post", return_value=analysis_payload), patch.object(
        client,
        "_get",
        side_effect=[edge_inventory_payload, build_mock_latest_report("edge1"), build_mock_latest_report("edge3")],
    ):
        response = client.analyze_network()

    returned_edge_ids = [edge["edge_id"] for edge in response["edges"]]
    self.assertEqual(returned_edge_ids, ["edge1", "edge3"])


def test_get_case_preserves_multi_edge_case_detail_shape(self):
    async def run_test():
        payload = {
            "case_id": "case-401",
            "primary_event_id": "event-401",
            "status": "investigating",
            "priority": "high",
            "edge_ids": ["edge1", "edge2"],
            "opened_at": "2026-04-14T10:00:00Z",
            "updated_at": "2026-04-14T10:05:00Z",
            "final_label": None,
            "final_confidence": None,
            "resolution_reason": None,
            "correlation_summary": {"edge_count": 2, "edge_ids": ["edge1", "edge2"]},
            "events": [],
            "timeline": [],
            "review": {"decision": "request_more_context"},
        }

        with patch.object(main.central_agent_client, "get_case", return_value=payload):
            response = await main.get_case("case-401")

        self.assertEqual(response["edge_ids"], ["edge1", "edge2"])
        self.assertEqual(response["correlation_summary"]["edge_count"], 2)

    import asyncio

    asyncio.run(run_test())
```

- [ ] **Step 2: Run the backend suite and confirm the new coverage fails first**

Run: `rtk python3 -m unittest console.backend.tests.test_control_plane -v`
Expected: FAIL on the newly added multi-edge assertions before the mapping code is aligned.

- [ ] **Step 3: Keep the backend mapping minimal and deterministic**

```python
# console/backend/app/central_client.py

def analyze_network(self) -> Dict[str, Any]:
    analysis = self._post("/api/v1/network/analyze")
    edge_inventory = self._get("/api/v1/edges")
    edge_rows = edge_inventory.get("edges", []) if isinstance(edge_inventory, dict) else edge_inventory

    requested_edge_ids = analysis.get("edge_ids") if isinstance(analysis, dict) else []
    selected_edge_ids = {
        str(edge_id).strip() for edge_id in requested_edge_ids if str(edge_id).strip()
    }

    edges: List[Dict[str, Any]] = []
    for edge in edge_rows:
        edge_id = str(edge.get("edge_id", "")).strip()
        if not edge_id:
            continue
        if selected_edge_ids and edge_id not in selected_edge_ids:
            continue
        latest_report = self._get(f"/api/v1/edges/{edge_id}/reports/latest")
        latest_view = build_edge_latest_report(latest_report)
        edges.append(
            {
                "edge_id": edge_id,
                "display_name": build_display_name(edge_id),
                "threat_count": latest_view["summary"]["threat_count"],
                "risk_level": latest_view["summary"]["risk_level"],
                "generated_at": latest_view["generated_at"],
            }
        )

    return {
        "analysis_id": analysis.get("analysis_id", "network-analysis"),
        "generated_at": utc_now_iso(),
        "summary": {
            "edge_count": len(edges),
            "edges_with_alerts": sum(1 for item in edges if item["threat_count"] > 0),
            "total_threats": sum(item["threat_count"] for item in edges),
            "highest_risk_edge": max(edges, key=lambda item: (item["threat_count"], item["risk_level"]))["edge_id"],
            "recommended_action": str((analysis.get("analysis", {}) or {}).get("recommended_actions", ["Review selected edges via central-agent"])[0]),
        },
        "edges": edges,
    }
```

- [ ] **Step 4: Re-run the backend suite**

Run: `rtk python3 -m unittest console.backend.tests.test_control_plane -v`
Expected: PASS, including the new multi-edge network and case detail assertions.

- [ ] **Step 5: Commit the backend validation slice**

```bash
rtk git add console/backend/tests/test_control_plane.py console/backend/app/central_client.py console/backend/app/main.py
rtk git commit -m "test(wp9): lock multi-edge control-plane validation"
```

### Task 3: Document the repeatable validation runbook and close the planning loop

**Files:**
- Modify: `docs/references/deployment.md`
- Modify: `docs/exec-plans/active-plan.md`
- Modify: `docs/exec-plans/tech-debt.md`
- Modify: `central-agent/tests/test_contract_governance.py`
- Test: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Add the failing documentation contract test**

```python
# central-agent/tests/test_contract_governance.py

def test_deployment_doc_mentions_wp9_validation_sequence(self):
    text = (DOCS_DIR / "references" / "deployment.md").read_text(encoding="utf-8")

    self.assertIn("rtk python3 -m unittest central-agent.tests.test_central_agent_api", text)
    self.assertIn("rtk python3 -m unittest console.backend.tests.test_control_plane", text)
    self.assertIn("payload", text.lower())
    self.assertIn("TD-012", text)
```

- [ ] **Step 2: Update the operator docs and phase-tracking docs**

````md
## 6.1 Phase 2 多 Edge 验证路径

按以下顺序执行 `WP-9` 验收：

```bash
rtk python3 -m unittest central-agent.tests.test_central_agent_api central-agent.tests.test_contract_governance -v
rtk python3 -m unittest console.backend.tests.test_control_plane -v
```

最低通过标准：

- 多 Edge `event package` 可挂入同一 `case_id`
- `case detail` 返回稳定排序的 `edge_ids` 与 `correlation_summary`
- 手动 `network analyze` 可按请求的 `edge_ids` 收敛到目标范围
- forbidden `payload_hex` / payload-like 字段继续被拒绝
- `TD-012` 在以上验证通过后关闭
````

```md
# docs/exec-plans/active-plan.md
- [x] **WP-9 多 Edge 集成验收与治理** `completed`
  - **完成情况**：已补齐多 Edge 上报、case/review、network analysis 与 governance 验证链路。
```

```md
# docs/exec-plans/tech-debt.md
| TD-012 | edge-agent | 多 Edge 实际联动与批量校验路径仍缺少集成 | 中 | `WP-9` 已完成并通过多 Edge 验证链路，关闭于 `2026-04-14` |
```

- [ ] **Step 3: Run the documentation and governance suite**

Run: `rtk python3 -m unittest central-agent.tests.test_contract_governance -v`
Expected: PASS, including the new deployment-guide assertion.

- [ ] **Step 4: Commit the runbook and phase-tracking updates**

```bash
rtk git add docs/references/deployment.md docs/exec-plans/active-plan.md docs/exec-plans/tech-debt.md central-agent/tests/test_contract_governance.py
rtk git commit -m "docs(wp9): record multi-edge validation closure"
```

---

## Self-Review

- Spec coverage: This plan covers the full WP-9 scope: multi-edge event reporting, shared-case review validation, manual network-analysis validation, governance regression coverage, operator runbook updates, and TD-012 closure criteria.
- Placeholder scan: Removed deferred notes and vague implementation language. Every task lists exact files, concrete tests, concrete commands, and commit boundaries.
- Type consistency: The plan uses the existing `EventPackageIn`, `NetworkAnalyzeRequest`, `AnalysisResponse`, and console backend control-plane shapes already present in the repo.
