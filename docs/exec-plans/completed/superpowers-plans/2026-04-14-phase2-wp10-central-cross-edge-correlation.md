# Phase 2 WP-10 Central Cross-Edge Correlation Enhancement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Strengthen `central-agent` as the cross-edge cognition plane by turning multi-edge case details and review results into operator-readable correlation outputs with explicit provenance.

**Architecture:** Keep the implementation inside the existing `central-agent` storage, API, and review-loop paths. Extend `build_correlation_summary()` so it derives deterministic cross-edge signals from already-permitted structured fields, surface those signals through `GET /api/v1/cases/{case_id}`, and enrich review outputs with a compact correlation snapshot instead of inventing a second correlation service.

**Tech Stack:** Python `unittest`, FastAPI, sqlite-backed `ReportStore`, existing central-agent API and review-loop suites, Markdown docs

---

### Task 1: Enrich case detail correlation summaries with explicit cross-edge signals

**Files:**
- Modify: `central-agent/tests/test_central_agent_api.py`
- Modify: `central-agent/app/storage.py`
- Modify: `central-agent/app/main.py`
- Test: `central-agent/tests/test_central_agent_api.py`

- [ ] **Step 1: Add the failing API test for cross-edge signal grouping**

```python
# central-agent/tests/test_central_agent_api.py

def test_case_detail_surfaces_cross_edge_identity_and_ioc_signals(self):
    async def run_test():
        first = build_event_payload("edge1", "event-501")
        first["reported_at"] = "2026-04-14T10:00:00Z"
        first["event"]["identity"]["host_id"] = "workstation-7"
        first["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]
        created = await self.main.create_event(self.main.EventPackageIn(**first))

        second = build_event_payload("edge2", "event-502")
        second["case_id"] = created.case_id
        second["reported_at"] = "2026-04-14T10:04:00Z"
        second["event"]["identity"]["host_id"] = "workstation-7"
        second["event"]["lightweight_evidence"]["iocs"] = ["dns:bad.example"]
        await self.main.create_event(self.main.EventPackageIn(**second))

        detail = await self.main.get_case(created.case_id)
        summary = detail.correlation_summary
        signals = summary["cross_edge_signals"]

        self.assertEqual(summary["cross_edge_signal_count"], 2)
        self.assertEqual(summary["time_window"]["window_seconds"], 240)
        self.assertEqual(signals[0]["signal_type"], "shared_identity")
        self.assertEqual(signals[0]["signal_value"], "host_id:workstation-7")
        self.assertEqual(signals[0]["edge_ids"], ["edge1", "edge2"])
        self.assertEqual(signals[1]["signal_type"], "shared_ioc")
        self.assertEqual(signals[1]["signal_value"], "dns:bad.example")

    import asyncio

    asyncio.run(run_test())
```

- [ ] **Step 2: Run the targeted API test and confirm it fails first**

Run: `rtk python3 -m unittest central-agent.tests.test_central_agent_api.CentralAgentApiTests.test_case_detail_surfaces_cross_edge_identity_and_ioc_signals -v`
Expected: FAIL because `correlation_summary` does not yet expose `cross_edge_signals`, `cross_edge_signal_count`, or `time_window`.

- [ ] **Step 3: Implement deterministic cross-edge signal extraction in storage**

```python
# central-agent/app/storage.py

def build_correlation_summary(self, case_id: str) -> dict[str, Any]:
    events = self.list_case_events(case_id)
    edge_ids = sorted({event["edge_id"] for event in events})
    label_counts: dict[str, int] = {}
    signal_map: dict[tuple[str, str, str], dict[str, Any]] = {}

    for event in events:
        payload = event.get("event", {})
        edge_assessment = payload.get("edge_assessment", {})
        label = edge_assessment.get("edge_label")
        normalized_label = label.strip() if isinstance(label, str) and label.strip() else "Unknown"
        label_counts[normalized_label] = label_counts.get(normalized_label, 0) + 1

        identity = payload.get("identity", {})
        for key in ("host_id", "asset_id", "user_id"):
            value = identity.get(key)
            if isinstance(value, str) and value.strip():
                self._collect_signal(
                    signal_map,
                    signal_type="shared_identity",
                    signal_key=key,
                    signal_value=f"{key}:{value.strip()}",
                    edge_id=event["edge_id"],
                    event_id=event["event_id"],
                    source_path=f"event.identity.{key}",
                )

        evidence = payload.get("lightweight_evidence", {})
        for raw_ioc in evidence.get("iocs", []) or []:
            if isinstance(raw_ioc, str) and raw_ioc.strip():
                self._collect_signal(
                    signal_map,
                    signal_type="shared_ioc",
                    signal_key="ioc",
                    signal_value=raw_ioc.strip(),
                    edge_id=event["edge_id"],
                    event_id=event["event_id"],
                    source_path="event.lightweight_evidence.iocs[]",
                )

    cross_edge_signals = [
        {
            "signal_type": item["signal_type"],
            "signal_key": item["signal_key"],
            "signal_value": item["signal_value"],
            "edge_ids": sorted(item["edge_ids"]),
            "event_ids": sorted(item["event_ids"]),
            "source_paths": sorted(item["source_paths"]),
        }
        for item in signal_map.values()
        if len(item["edge_ids"]) >= 2
    ]
    cross_edge_signals.sort(key=lambda item: (item["signal_type"], item["signal_value"]))

    return {
        "case_id": case_id,
        "event_count": len(events),
        "edge_count": len(edge_ids),
        "edge_ids": edge_ids,
        "label_counts": label_counts,
        "cross_edge_signal_count": len(cross_edge_signals),
        "cross_edge_signals": cross_edge_signals,
        "time_window": self._build_time_window(events),
    }
```

- [ ] **Step 4: Re-run the API suite**

Run: `rtk python3 -m unittest central-agent.tests.test_central_agent_api -v`
Expected: PASS, including the new cross-edge signal test and the existing case-detail coverage.

- [ ] **Step 5: Commit the correlation-summary slice**

```bash
rtk git add central-agent/tests/test_central_agent_api.py central-agent/app/storage.py central-agent/app/main.py
rtk git commit -m "feat(wp10): enrich cross-edge correlation summary"
```

### Task 2: Make review outputs explain how the central decision used cross-edge context

**Files:**
- Modify: `central-agent/tests/test_review_loop.py`
- Modify: `central-agent/tests/test_central_agent_api.py`
- Modify: `central-agent/app/review_loop.py`
- Modify: `central-agent/app/main.py`
- Test: `central-agent/tests/test_review_loop.py`
- Test: `central-agent/tests/test_central_agent_api.py`

- [ ] **Step 1: Add the failing review-loop and API tests**

```python
# central-agent/tests/test_review_loop.py

async def test_review_returns_cross_edge_context_for_resolved_case(self):
    store = FakeStore(
        event_edge_label="Botnet",
        available_levels=["summary_plus"],
        lightweight_evidence={"key_tokens": ["dns", "txt"]},
    )
    store._case["edge_ids"] = ["edge-a", "edge-b"]
    store.build_correlation_summary = lambda case_id: {
        "case_id": case_id,
        "edge_ids": ["edge-a", "edge-b"],
        "cross_edge_signal_count": 1,
        "cross_edge_signals": [
            {
                "signal_type": "shared_ioc",
                "signal_key": "ioc",
                "signal_value": "dns:bad.example",
                "edge_ids": ["edge-a", "edge-b"],
                "event_ids": ["event-001", "event-002"],
                "source_paths": ["event.lightweight_evidence.iocs[]"],
            }
        ],
        "time_window": {"window_seconds": 240},
    }
    llm_client = AsyncMock()
    llm_client.analyze = AsyncMock(
        return_value={
            "provider_response_id": "resp-case",
            "model": "mock-case-model",
            "analysis": {
                "final_label": "Botnet",
                "confidence": 0.93,
                "reason": "Signals across both edges confirm the label.",
            },
        }
    )
    loop = ReviewLoop(store=store, llm_client=llm_client, edge_client=AsyncMock())

    result = await loop.review_case("case-001")

    self.assertEqual(result["decision"], "confirm")
    self.assertEqual(result["context"]["review_scope"], "cross_edge")
    self.assertEqual(result["context"]["signal_count"], 1)
    self.assertEqual(result["context"]["correlated_edge_ids"], ["edge-a", "edge-b"])
    self.assertEqual(store.timeline[-1]["payload"]["review_scope"], "cross_edge")


# central-agent/tests/test_central_agent_api.py

def test_review_case_response_exposes_correlation_snapshot(self):
    async def run_test():
        first = build_event_payload("edge1", "event-601")
        first["event"]["identity"]["host_id"] = "workstation-7"
        created = await self.main.create_event(self.main.EventPackageIn(**first))

        second = build_event_payload("edge2", "event-602")
        second["case_id"] = created.case_id
        second["event"]["identity"]["host_id"] = "workstation-7"
        await self.main.create_event(self.main.EventPackageIn(**second))

        self.main.llm_client.analyze = AsyncMock(
            return_value={
                "provider_response_id": "resp-case-601",
                "model": "mock-case-model",
                "analysis": {
                    "final_label": "Botnet",
                    "confidence": 0.94,
                    "reason": "Shared host identity aligns across both edges.",
                },
            }
        )

        reviewed = await self.main.review_case(created.case_id)
        detail = await self.main.get_case(created.case_id)

        self.assertEqual(reviewed.context["review_scope"], "cross_edge")
        self.assertEqual(reviewed.context["signal_count"], 1)
        self.assertEqual(detail.review["review_scope"], "cross_edge")
        self.assertEqual(detail.review["signal_count"], 1)

    import asyncio

    asyncio.run(run_test())
```

- [ ] **Step 2: Run the targeted review tests and confirm they fail first**

Run: `rtk python3 -m unittest central-agent.tests.test_review_loop central-agent.tests.test_central_agent_api -v`
Expected: FAIL because resolved review responses do not yet include a correlation snapshot.

- [ ] **Step 3: Add a compact correlation snapshot to resolved review results**

```python
# central-agent/app/review_loop.py

def _build_review_context(self, correlation: dict[str, Any]) -> dict[str, Any]:
    edge_ids = sorted(str(edge_id) for edge_id in correlation.get("edge_ids", []) if str(edge_id).strip())
    signal_rows = correlation.get("cross_edge_signals", []) or []
    highlights = [
        {
            "signal_type": item["signal_type"],
            "signal_value": item["signal_value"],
            "edge_ids": item["edge_ids"],
        }
        for item in signal_rows[:3]
        if isinstance(item, dict)
    ]
    review_scope = "cross_edge" if len(edge_ids) >= 2 or bool(highlights) else "single_edge"
    return {
        "review_scope": review_scope,
        "correlated_edge_ids": edge_ids,
        "signal_count": int(correlation.get("cross_edge_signal_count", 0)),
        "top_signals": highlights,
    }


async def review_case(self, case_id: str) -> dict[str, Any]:
    ...
    review_context = self._build_review_context(correlation)
    self.store.append_timeline_entry(
        case_id,
        "case_reviewed",
        {
            "decision": decision,
            "final_label": analysis["final_label"],
            "final_confidence": analysis["confidence"],
            "resolution_reason": analysis["reason"],
            **review_context,
        },
    )
    ...
    return {
        "case_id": case_id,
        "decision": decision,
        "final_label": analysis["final_label"],
        "final_confidence": analysis["confidence"],
        "reason": analysis["reason"],
        "context": review_context,
    }
```

- [ ] **Step 4: Re-run the review-focused suites**

Run: `rtk python3 -m unittest central-agent.tests.test_review_loop central-agent.tests.test_central_agent_api -v`
Expected: PASS, including the new cross-edge review snapshot coverage.

- [ ] **Step 5: Commit the review-semantic slice**

```bash
rtk git add central-agent/tests/test_review_loop.py central-agent/tests/test_central_agent_api.py central-agent/app/review_loop.py central-agent/app/main.py
rtk git commit -m "feat(wp10): expose cross-edge review context"
```

### Task 3: Document the cross-edge correlation contract for operators and downstream consumers

**Files:**
- Modify: `central-agent/tests/test_contract_governance.py`
- Modify: `docs/references/api_specs.md`
- Modify: `docs/design-docs/architecture.md`
- Test: `central-agent/tests/test_contract_governance.py`

- [ ] **Step 1: Add the failing documentation contract test**

```python
# central-agent/tests/test_contract_governance.py

def test_api_spec_documents_cross_edge_correlation_shape(self):
    text = (DOCS_DIR / "references" / "api_specs.md").read_text(encoding="utf-8")

    self.assertIn("cross_edge_signal_count", text)
    self.assertIn("cross_edge_signals", text)
    self.assertIn("signal_type", text)
    self.assertIn("signal_value", text)
    self.assertIn("review_scope", text)
```

- [ ] **Step 2: Update the API and architecture docs with the new response shape**

````md
# docs/references/api_specs.md
"correlation_summary": {
  "case_id": "case-001",
  "event_count": 2,
  "edge_count": 2,
  "edge_ids": ["edge1", "edge2"],
  "label_counts": {
    "Botnet": 2
  },
  "cross_edge_signal_count": 2,
  "cross_edge_signals": [
    {
      "signal_type": "shared_identity",
      "signal_key": "host_id",
      "signal_value": "host_id:workstation-7",
      "edge_ids": ["edge1", "edge2"],
      "event_ids": ["event-501", "event-502"],
      "source_paths": ["event.identity.host_id"]
    },
    {
      "signal_type": "shared_ioc",
      "signal_key": "ioc",
      "signal_value": "dns:bad.example",
      "edge_ids": ["edge1", "edge2"],
      "event_ids": ["event-501", "event-502"],
      "source_paths": ["event.lightweight_evidence.iocs[]"]
    }
  ],
  "time_window": {
    "first_reported_at": "2026-04-14T10:00:00Z",
    "last_reported_at": "2026-04-14T10:04:00Z",
    "window_seconds": 240
  }
}

"review": {
  "decision": "confirm",
  "review_scope": "cross_edge",
  "signal_count": 2,
  "correlated_edge_ids": ["edge1", "edge2"],
  "top_signals": [
    {"signal_type": "shared_identity", "signal_value": "host_id:workstation-7", "edge_ids": ["edge1", "edge2"]}
  ]
}
````

````md
# docs/design-docs/architecture.md
- `central-agent` 的 `correlation_summary` 必须说明信号来源、涉及的 `edge_id`、对应 `event_id` 和时间窗。
- `case_reviewed` payload 必须保留 `review_scope`、`signal_count` 与 `top_signals`，方便 `console` 直接展示跨 Edge 依据。
- 这些关联信号只能来自已允许上云的结构化字段，不能通过默认原始 `payload` 或 `pcap` 推导。
````

- [ ] **Step 3: Run the contract-governance suite**

Run: `rtk python3 -m unittest central-agent.tests.test_contract_governance -v`
Expected: PASS, including the new documentation-contract assertion.

- [ ] **Step 4: Commit the doc contract slice**

```bash
rtk git add central-agent/tests/test_contract_governance.py docs/references/api_specs.md docs/design-docs/architecture.md
rtk git commit -m "docs(wp10): describe cross-edge correlation contract"
```

---

## Self-Review

- Spec coverage: This plan covers the full WP-10 scope: case-detail correlation summary improvements, at least one queryable class of cross-edge correlation (`shared_identity` and `shared_ioc`), clearer review semantics, and operator-facing documentation.
- Placeholder scan: Removed vague implementation notes. Each step includes exact test code, target response shapes, commands, and commits.
- Type consistency: `correlation_summary`, `review_scope`, and `top_signals` use the same property names across storage, review loop, API responses, and docs.
