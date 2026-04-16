# Demo Classification Credibility Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the demo path produce edge-targeted, incident-first, guardrailed detection results that are credible on the console and consistent in central reporting.

**Architecture:** Tighten the edge classification path first by replacing free-form parsing with a structured LLM contract, then add a thin guardrail layer and an incident aggregator before updating reporting and UI consumers. In parallel, correct the multi-edge test entry semantics so a normal upload targets one selected edge by default and only uses fan-out in an explicit broadcast mode.

**Tech Stack:** FastAPI, httpx, Pydantic, unittest/pytest, React, TypeScript, Vite

---

## File Structure

### Edge Runtime

- Create: `edge-agent/app/classification_contract.py`
  - Owns structured prompt generation, strict JSON parsing, label normalization, and parse failure metadata.
- Create: `edge-agent/app/classification_guardrails.py`
  - Owns the minimal “never let obviously bad traffic land as Normal” policy.
- Create: `edge-agent/app/incident_aggregator.py`
  - Owns grouping threat rows into incident rows for presentation and reporting.
- Modify: `edge-agent/app/main.py`
  - Integrates structured classification, guardrails, incident aggregation, and richer result metadata.
- Modify: `edge-agent/app/report_mapper.py`
  - Carries incident data and final labels into the central report contract.
- Modify: `edge-agent/app/traffic_tokenizer.py`
  - Stops free-form classification parsing and delegates to the structured contract helper.

### Edge Tests

- Create: `edge-agent/tests/test_classification_contract.py`
  - Verifies strict parsing, invalid-output fallback, and label normalization.
- Create: `edge-agent/tests/test_classification_guardrails.py`
  - Verifies strong-risk flows are not allowed to fall back to `Normal`.
- Create: `edge-agent/tests/test_incident_aggregator.py`
  - Verifies threat rows collapse into a smaller incident list with stable summaries.
- Modify: `edge-agent/tests/test_pipeline_reporting.py`
  - Verifies final result shape now includes incidents and final label provenance.
- Modify: `edge-agent/tests/test_report_mapper.py`
  - Verifies central payload keeps final labels and incident-aware summary data.

### Console Backend

- Create: `console/backend/app/edge_routing.py`
  - Owns edge selection, edge URL resolution, and broadcast routing rules for test uploads.
- Modify: `console/backend/app/main.py`
  - Replaces the single fixed `EDGE_AGENT_URL` upload flow with target-edge and optional broadcast semantics.
- Modify: `console/backend/tests/test_demo_samples.py`
  - Verifies single-edge targeting remains the default and broadcast is explicit.

### Console Frontend

- Modify: `console/frontend/src/types/api.ts`
  - Adds incident shapes, per-threat provenance fields, and edge-targeted detection request fields.
- Modify: `console/frontend/src/api/client.ts`
  - Sends `edge_id` for normal demo/upload requests and an explicit flag/list for broadcast.
- Modify: `console/frontend/src/App.tsx`
  - Adds edge selector and explicit broadcast control for test uploads.
- Modify: `console/frontend/src/components/ResultArchive.tsx`
  - Switches the default result view from raw threats to incidents-first.
- Modify: `console/frontend/src/lib/view-models.ts`
  - Derives hero cards and overview content from incidents/final labels instead of raw anomaly count only.
- Modify: `console/frontend/src/App.test.tsx`
  - Verifies edge-targeted upload controls and incident-first rendering.
- Modify: `console/frontend/src/components/ResultArchive.test.tsx`
  - Verifies incidents render before threat-level detail.
- Modify: `console/frontend/src/lib/view-models.test.ts`
  - Verifies incident-aware summary metrics and demo detection request payloads.

### Central Compatibility

- Modify: `central-agent/app/models.py`
  - Allows the enriched report context/summary fields needed for incident-aware reporting without breaking validation.
- Modify: `console/backend/app/central_client.py`
  - Normalizes incidents and final-label summary for console consumption from central report envelopes.
- Modify: `central-agent/tests/test_contract_governance.py`
  - Verifies central still accepts structured report payloads with the added incident/context blocks.
- Modify: `console/backend/tests/test_control_plane.py`
  - Verifies edge summaries and latest report display read the new fields correctly.

---

### Task 1: Replace Free-Form LLM Parsing with a Structured Classification Contract

**Files:**
- Create: `edge-agent/app/classification_contract.py`
- Modify: `edge-agent/app/traffic_tokenizer.py`
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_classification_contract.py`

- [ ] **Step 1: Write the failing contract tests**

```python
from app.classification_contract import (
    ClassificationParseResult,
    build_classification_prompt,
    parse_classification_response,
)


def test_parse_classification_response_accepts_valid_json():
    response = '{"label":"Exploit","confidence":0.88,"rationale":"SMB exploit pattern","evidence_signals":["dst_port_445"]}'

    result = parse_classification_response(response)

    assert isinstance(result, ClassificationParseResult)
    assert result.label == "Exploit"
    assert result.confidence == 0.88
    assert result.parse_status == "ok"
    assert result.evidence_signals == ["dst_port_445"]


def test_parse_classification_response_downgrades_invalid_json_to_suspicious():
    response = "Classification: this looks malicious and definitely not normal"

    result = parse_classification_response(response)

    assert result.label == "Suspicious"
    assert result.parse_status == "parse_failed"
    assert result.guardrail_candidate is True


def test_build_classification_prompt_requires_json_only_output():
    prompt = build_classification_prompt(
        flow_text="<pck>0011",
        five_tuple={"src_ip": "10.0.0.5", "dst_ip": "10.0.0.10", "src_port": 4444, "dst_port": 445, "protocol": "TCP"},
    )

    assert "Return JSON only" in prompt
    assert '"label"' in prompt
    assert "Exploit" in prompt
```

- [ ] **Step 2: Run the contract tests to verify they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_contract.py`

Expected: FAIL with `ModuleNotFoundError` or missing symbol errors for `classification_contract`.

- [ ] **Step 3: Implement the minimal structured contract helper**

```python
from dataclasses import dataclass, field
import json


ALLOWED_LABELS = {"Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal"}


@dataclass
class ClassificationParseResult:
    label: str
    confidence: float | None
    rationale: str
    evidence_signals: list[str] = field(default_factory=list)
    parse_status: str = "ok"
    raw_response: str = ""
    guardrail_candidate: bool = False


def build_classification_prompt(*, flow_text: str, five_tuple: dict) -> str:
    return (
        "You are a network traffic classifier. Return JSON only. "
        'Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"].\n'
        'Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}\n'
        f"Five-tuple: {json.dumps(five_tuple, ensure_ascii=False)}\n"
        f"Flow text: {flow_text}"
    )


def parse_classification_response(response: str) -> ClassificationParseResult:
    try:
        payload = json.loads(response)
    except json.JSONDecodeError:
        return ClassificationParseResult(
            label="Suspicious",
            confidence=None,
            rationale="LLM returned non-JSON output",
            parse_status="parse_failed",
            raw_response=response[:300],
            guardrail_candidate=True,
        )

    label = str(payload.get("label", "")).strip()
    if label not in ALLOWED_LABELS:
        return ClassificationParseResult(
            label="Suspicious",
            confidence=None,
            rationale="LLM returned an invalid label",
            parse_status="invalid_label",
            raw_response=response[:300],
            guardrail_candidate=True,
        )

    return ClassificationParseResult(
        label=label,
        confidence=float(payload["confidence"]) if payload.get("confidence") is not None else None,
        rationale=str(payload.get("rationale", "")).strip(),
        evidence_signals=[str(item) for item in payload.get("evidence_signals", []) if str(item).strip()],
        parse_status="ok",
        raw_response=response[:300],
        guardrail_candidate=(label == "Normal"),
    )
```

- [ ] **Step 4: Wire the contract into edge classification**

```python
from .classification_contract import build_classification_prompt, parse_classification_response

prompt = build_classification_prompt(
    flow_text=flow_text,
    five_tuple=flow.five_tuple.to_dict(),
)
llm_response = await call_llm_service(prompt, max_tokens=96)
parsed = parse_classification_response(llm_response.get("content", ""))
```

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_contract.py`

Expected: PASS

- [ ] **Step 5: Commit the contract work**

```bash
rtk git add edge-agent/app/classification_contract.py edge-agent/app/traffic_tokenizer.py edge-agent/app/main.py edge-agent/tests/test_classification_contract.py
rtk git commit -m "feat: add structured edge classification contract"
```

### Task 2: Add Guardrails so Obvious Risk Cannot Collapse into `Normal`

**Files:**
- Create: `edge-agent/app/classification_guardrails.py`
- Modify: `edge-agent/app/main.py`
- Test: `edge-agent/tests/test_classification_guardrails.py`

- [ ] **Step 1: Write the failing guardrail tests**

```python
from app.classification_guardrails import apply_guardrails


def test_guardrails_override_normal_for_smb_exploit_like_flow():
    classification = {
        "llm_raw_label": "Normal",
        "llm_confidence": 0.52,
        "final_label": "Normal",
        "final_reason": "raw llm",
    }
    flow = {
        "five_tuple": {"dst_port": 445, "protocol": "TCP"},
        "flow_metadata": {"packet_count": 10, "byte_count": 4200},
    }

    result = apply_guardrails(flow=flow, classification=classification, svm_confidence=0.91)

    assert result["final_label"] == "Suspicious"
    assert result["guardrail_adjusted"] is True
    assert result["final_reason"] == "overruled_by_guardrail"


def test_guardrails_keep_high_confidence_non_normal_label():
    classification = {
        "llm_raw_label": "Exploit",
        "llm_confidence": 0.88,
        "final_label": "Exploit",
        "final_reason": "raw llm",
    }
    flow = {"five_tuple": {"dst_port": 445, "protocol": "TCP"}, "flow_metadata": {"packet_count": 10, "byte_count": 4200}}

    result = apply_guardrails(flow=flow, classification=classification, svm_confidence=0.91)

    assert result["final_label"] == "Exploit"
    assert result["guardrail_adjusted"] is False
```

- [ ] **Step 2: Run the guardrail tests to verify they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_guardrails.py`

Expected: FAIL because `classification_guardrails.py` does not exist yet.

- [ ] **Step 3: Implement the minimal guardrail module**

```python
def apply_guardrails(*, flow: dict, classification: dict, svm_confidence: float | None) -> dict:
    result = dict(classification)
    result.setdefault("guardrail_adjusted", False)

    dst_port = int((flow.get("five_tuple") or {}).get("dst_port") or 0)
    packet_count = int((flow.get("flow_metadata") or {}).get("packet_count") or 0)
    llm_raw_label = str(result.get("llm_raw_label") or result.get("final_label") or "Suspicious")
    llm_confidence = result.get("llm_confidence")

    suspicious_smb = dst_port == 445 and packet_count >= 3
    low_confidence_normal = llm_raw_label == "Normal" and (llm_confidence is None or llm_confidence < 0.8)

    if suspicious_smb and low_confidence_normal and (svm_confidence or 0) >= 0.7:
        result["final_label"] = "Suspicious"
        result["guardrail_adjusted"] = True
        result["final_reason"] = "overruled_by_guardrail"

    return result
```

- [ ] **Step 4: Apply guardrails inside threat construction**

```python
classification = {
    "llm_raw_label": parsed.label,
    "llm_confidence": parsed.confidence,
    "final_label": parsed.label,
    "final_reason": parsed.parse_status,
}
classification = apply_guardrails(
    flow={
        "five_tuple": flow.five_tuple.to_dict(),
        "flow_metadata": {
            "packet_count": flow.packet_count,
            "byte_count": flow.total_bytes,
        },
    },
    classification=classification,
    svm_confidence=anomaly["svm_confidence"],
)
```

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_guardrails.py`

Expected: PASS

- [ ] **Step 5: Commit the guardrail work**

```bash
rtk git add edge-agent/app/classification_guardrails.py edge-agent/app/main.py edge-agent/tests/test_classification_guardrails.py
rtk git commit -m "feat: guardrail suspicious traffic before reporting normal"
```

### Task 3: Aggregate Threat Rows into Incident Rows and Report Final Labels

**Files:**
- Create: `edge-agent/app/incident_aggregator.py`
- Modify: `edge-agent/app/main.py`
- Modify: `edge-agent/app/report_mapper.py`
- Test: `edge-agent/tests/test_incident_aggregator.py`
- Test: `edge-agent/tests/test_report_mapper.py`

- [ ] **Step 1: Write the failing incident tests**

```python
from app.incident_aggregator import aggregate_incidents


def test_aggregate_incidents_groups_related_smb_findings():
    threats = [
        {
            "id": "threat-001",
            "five_tuple": {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.10", "dst_port": 445, "protocol": "TCP"},
            "classification": {"final_label": "Suspicious"},
            "analysis": {"evidence_signals": ["dst_port_445"]},
        },
        {
            "id": "threat-002",
            "five_tuple": {"src_ip": "10.0.0.5", "dst_ip": "10.0.0.10", "dst_port": 445, "protocol": "TCP"},
            "classification": {"final_label": "Suspicious"},
            "analysis": {"evidence_signals": ["dst_port_445"]},
        },
    ]

    incidents = aggregate_incidents(threats)

    assert len(incidents) == 1
    assert incidents[0]["final_label"] == "Suspicious"
    assert incidents[0]["supporting_threat_count"] == 2
```

- [ ] **Step 2: Run the incident tests to verify they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_incident_aggregator.py`

Expected: FAIL with missing module/function.

- [ ] **Step 3: Implement the minimal incident aggregator**

```python
def aggregate_incidents(threats: list[dict]) -> list[dict]:
    buckets: dict[tuple[str, str, int], list[dict]] = {}
    for threat in threats:
        five_tuple = threat.get("five_tuple") or {}
        classification = threat.get("classification") or {}
        bucket_key = (
            str(classification.get("final_label") or "Suspicious"),
            str(five_tuple.get("dst_ip") or ""),
            int(five_tuple.get("dst_port") or 0),
        )
        buckets.setdefault(bucket_key, []).append(threat)

    incidents = []
    for index, ((label, dst_ip, dst_port), grouped) in enumerate(sorted(buckets.items()), start=1):
        incidents.append(
            {
                "incident_id": f"incident-{index:03d}",
                "headline": f"{label} activity toward {dst_ip}:{dst_port}",
                "final_label": label,
                "risk_level": "high" if label in {"Exploit", "Malware", "C2"} else "medium",
                "supporting_threat_count": len(grouped),
                "top_evidence_signals": sorted(
                    {
                        signal
                        for threat in grouped
                        for signal in ((threat.get("analysis") or {}).get("evidence_signals") or [])
                    }
                )[:3],
                "primary_five_tuples": [grouped[0].get("five_tuple") or {}],
                "rationale": f"{len(grouped)} related anomalous flows were grouped into one incident.",
            }
        )
    return incidents
```

- [ ] **Step 4: Include incidents in edge results and report payloads**

```python
incidents = aggregate_incidents(threats)
result["incidents"] = incidents

context = {
    "analysis_constraints": {
        "max_time_window_s": max_time_window,
        "max_packet_count": max_packet_count,
        "max_token_length": max_token_length,
    },
    "incidents": result.get("incidents", []),
}
```

Run:
- `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_incident_aggregator.py`
- `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_report_mapper.py`

Expected: PASS

- [ ] **Step 5: Commit the incident work**

```bash
rtk git add edge-agent/app/incident_aggregator.py edge-agent/app/main.py edge-agent/app/report_mapper.py edge-agent/tests/test_incident_aggregator.py edge-agent/tests/test_report_mapper.py
rtk git commit -m "feat: aggregate edge threats into incidents"
```

### Task 4: Make Test Uploads Edge-Targeted by Default and Broadcast-Only by Explicit Choice

**Files:**
- Create: `console/backend/app/edge_routing.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/tests/test_demo_samples.py`
- Modify: `console/frontend/src/api/client.ts`
- Modify: `console/frontend/src/types/api.ts`
- Modify: `console/frontend/src/App.tsx`
- Modify: `console/frontend/src/lib/view-models.test.ts`

- [ ] **Step 1: Write the failing backend routing tests**

```python
from app.edge_routing import resolve_edge_targets


def test_resolve_edge_targets_defaults_to_single_selected_edge():
    targets = resolve_edge_targets(
        selected_edge_id="edge2",
        broadcast_edge_ids=[],
        edge_url_map={"edge1": "http://edge-agent:8002", "edge2": "http://edge-agent-edge2:8002"},
    )

    assert targets == [("edge2", "http://edge-agent-edge2:8002")]


def test_resolve_edge_targets_requires_explicit_broadcast_flag():
    targets = resolve_edge_targets(
        selected_edge_id="edge1",
        broadcast_edge_ids=["edge1", "edge2"],
        edge_url_map={"edge1": "http://edge-agent:8002", "edge2": "http://edge-agent-edge2:8002"},
        broadcast_enabled=False,
    )

    assert targets == [("edge1", "http://edge-agent:8002")]
```

- [ ] **Step 2: Run the backend routing tests to verify they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q console/backend/tests/test_demo_samples.py -k edge_targets`

Expected: FAIL because `edge_routing.py` and new tests do not exist yet.

- [ ] **Step 3: Implement backend edge routing**

```python
def resolve_edge_targets(
    *,
    selected_edge_id: str,
    broadcast_edge_ids: list[str],
    edge_url_map: dict[str, str],
    broadcast_enabled: bool = False,
) -> list[tuple[str, str]]:
    if broadcast_enabled and broadcast_edge_ids:
        return [(edge_id, edge_url_map[edge_id]) for edge_id in broadcast_edge_ids if edge_id in edge_url_map]
    if selected_edge_id not in edge_url_map:
        raise ValueError(f"Unknown edge_id: {selected_edge_id}")
    return [(selected_edge_id, edge_url_map[selected_edge_id])]
```

- [ ] **Step 4: Update request and UI payloads for explicit edge selection**

```ts
export async function startDemoDetection(
  sampleId: string,
  edgeId: string,
  broadcastEdgeIds: string[] = [],
): Promise<DetectionResponse> {
  const response = await fetch(`${API_BASE}/detect-demo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      sample_id: sampleId,
      edge_id: edgeId,
      broadcast_edge_ids: broadcastEdgeIds,
      broadcast_enabled: broadcastEdgeIds.length > 0,
    }),
  })
  return response.json()
}
```

Run:
- `rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_demo_samples -v`
- `rtk /root/anxun/.venv/bin/python -m vitest run console/frontend/src/lib/view-models.test.ts`

Expected: backend tests PASS; frontend tests PASS once request payload expectations are updated.

- [ ] **Step 5: Commit the routing work**

```bash
rtk git add console/backend/app/edge_routing.py console/backend/app/main.py console/backend/tests/test_demo_samples.py console/frontend/src/api/client.ts console/frontend/src/types/api.ts console/frontend/src/App.tsx console/frontend/src/lib/view-models.test.ts
rtk git commit -m "feat: target demo uploads to selected edge by default"
```

### Task 5: Render Incident-First Results and Keep Central/Console Summaries Consistent

**Files:**
- Modify: `central-agent/app/models.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Modify: `console/frontend/src/components/ResultArchive.tsx`
- Modify: `console/frontend/src/components/ResultArchive.test.tsx`
- Modify: `console/frontend/src/lib/view-models.ts`
- Modify: `console/frontend/src/App.test.tsx`

- [ ] **Step 1: Write the failing incident-first presentation tests**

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
  expect(screen.getByText('高风险')).toBeInTheDocument()
})
```

- [ ] **Step 2: Run the incident-first tests to verify they fail**

Run:
- `rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v`
- `rtk /root/anxun/.venv/bin.pytest -q console/frontend/src/components/ResultArchive.test.tsx`

Expected: FAIL because incidents are not yet modeled or rendered.

- [ ] **Step 3: Extend central and frontend result types**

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

```ts
export interface Incident {
  incident_id: string
  headline: string
  final_label: string
  risk_level: string
  supporting_threat_count: number
  top_evidence_signals: string[]
  primary_five_tuples: Array<Record<string, unknown>>
  rationale: string
}
```

- [ ] **Step 4: Render incidents before threat-level detail**

```tsx
const incidents = result.incidents ?? []
const hasIncidents = incidents.length > 0

{hasIncidents && (
  <section aria-label="事件结论">
    {incidents.map((incident) => (
      <article key={incident.incident_id}>
        <h3>{incident.headline}</h3>
        <p>{incident.rationale}</p>
        <span>{incident.risk_level === 'high' ? '高风险' : '中风险'}</span>
      </article>
    ))}
  </section>
)}
```

Run:
- `rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v`
- `rtk /root/anxun/.venv/bin.pytest -q console/frontend/src/components/ResultArchive.test.tsx`
- `rtk /root/anxun/.venv/bin.pytest -q console/frontend/src/App.test.tsx`

Expected: PASS

- [ ] **Step 5: Commit the presentation work**

```bash
rtk git add central-agent/app/models.py console/backend/app/central_client.py console/backend/tests/test_control_plane.py console/frontend/src/components/ResultArchive.tsx console/frontend/src/components/ResultArchive.test.tsx console/frontend/src/lib/view-models.ts console/frontend/src/App.test.tsx console/frontend/src/types/api.ts
rtk git commit -m "feat: render incident-first demo results"
```

### Task 6: Run Full Verification on Real Demo Paths

**Files:**
- Modify: `docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md` only if acceptance language needs factual updates after verification

- [ ] **Step 1: Rebuild only the services touched by implementation**

Run: `rtk env DOCKER_BUILDKIT=0 docker build -t tanwei-edge-agent:latest edge-agent`

Expected: `Successfully tagged tanwei-edge-agent:latest`

- [ ] **Step 2: Recreate the multi-edge runtime**

Run: `rtk docker compose --profile multi-edge up -d --force-recreate --no-build console edge-agent edge-agent-edge2 edge-agent-edge3 central-agent llm-service svm-filter-service`

Expected: all listed services return to `Up ... (healthy)` in `rtk docker compose --profile multi-edge ps`

- [ ] **Step 3: Verify single-edge upload semantics**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge2","broadcast_enabled":false,"broadcast_edge_ids":[]}'
```

Expected:
- response includes one task id bound to `edge2`
- only `tanwei-edge-agent-edge2` logs a new `Task created`

- [ ] **Step 4: Verify explicit broadcast semantics**

Run:

```bash
rtk proxy curl -s -X POST http://localhost:3000/api/detect-demo \
  -H 'Content-Type: application/json' \
  -d '{"sample_id":"永恒之蓝.pcapng","edge_id":"edge1","broadcast_enabled":true,"broadcast_edge_ids":["edge1","edge2","edge3"]}'
```

Expected:
- response includes all targeted edge ids
- all three edge containers receive tasks
- UI/backend marks the task as broadcast/comparison mode

- [ ] **Step 5: Verify incident-first credibility acceptance**

Run:
- `rtk proxy curl -s http://localhost:3000/api/edges`
- `rtk proxy curl -s http://localhost:8003/api/v1/edges/edge1/reports/latest`

Expected:
- latest report summary headline is not `Normal`
- report contains `incidents`
- console edge summary and latest report agree on the risk headline

- [ ] **Step 6: Commit any verification-only doc adjustments**

```bash
rtk git add docs/superpowers/specs/2026-04-16-demo-classification-credibility-design.md
rtk git commit -m "docs: update demo credibility acceptance notes"
```

Only do this commit if the spec text needs factual post-implementation adjustment. If no doc change is needed, skip the commit and note that verification completed without doc edits.

---

## Self-Review

### Spec Coverage

- Structured JSON-only classification contract: covered by Task 1
- Guardrail-based `Normal` suppression: covered by Task 2
- Incident aggregation and incident-first display: covered by Tasks 3 and 5
- Multi-edge test entry semantics correction: covered by Task 4
- Real demo verification on `永恒之蓝.pcapng`: covered by Task 6

### Placeholder Scan

- No `TODO`, `TBD`, or deferred “handle this later” steps remain
- Each task lists exact file paths, commands, and concrete code snippets

### Type Consistency

- Uses one stable label path: `llm_raw_label -> final_label`
- Uses one stable aggregation name: `incidents`
- Uses one stable routing concept: `edge_id` plus explicit `broadcast_enabled` / `broadcast_edge_ids`

