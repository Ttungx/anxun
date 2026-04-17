# Edge Guardrail and Aggregation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prevent obviously risky traffic from collapsing into `Normal`, then aggregate many raw threat rows into a smaller set of incident rows suitable for reporting and presentation.

**Architecture:** Build two small edge-side helpers, one for guardrail correction and one for incident aggregation. Integrate both into edge result construction and report mapping while preserving raw threat traceability.

**Tech Stack:** Python, FastAPI, pytest

---

## File Structure

- Create: `edge-agent/app/classification_guardrails.py`
  - Owns the minimum safe “do not return obvious risk as Normal” policy.
- Create: `edge-agent/app/incident_aggregator.py`
  - Owns threat bucketing and incident summary generation.
- Modify: `edge-agent/app/main.py`
  - Applies guardrails, attaches final labels, and includes incidents in results.
- Modify: `edge-agent/app/report_mapper.py`
  - Carries incidents and final-label metadata into edge reports.
- Create: `edge-agent/tests/test_classification_guardrails.py`
- Create: `edge-agent/tests/test_incident_aggregator.py`
- Modify: `edge-agent/tests/test_report_mapper.py`

---

### Task 1: Add Guardrail Tests and Implementation

**Files:**
- Create: `edge-agent/tests/test_classification_guardrails.py`
- Create: `edge-agent/app/classification_guardrails.py`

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
    flow = {"five_tuple": {"dst_port": 445, "protocol": "TCP"}, "flow_metadata": {"packet_count": 10}}

    result = apply_guardrails(flow=flow, classification=classification, svm_confidence=0.91)

    assert result["final_label"] == "Suspicious"
    assert result["guardrail_adjusted"] is True
```

- [ ] **Step 2: Run the guardrail tests to confirm they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_guardrails.py`

Expected: FAIL because the module does not exist yet.

- [ ] **Step 3: Implement the minimal guardrail helper**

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

- [ ] **Step 4: Re-run the guardrail tests**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_guardrails.py`

Expected: PASS

### Task 2: Aggregate Threats into Incidents

**Files:**
- Create: `edge-agent/tests/test_incident_aggregator.py`
- Create: `edge-agent/app/incident_aggregator.py`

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
    assert incidents[0]["supporting_threat_count"] == 2
```

- [ ] **Step 2: Run the incident tests to confirm they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_incident_aggregator.py`

Expected: FAIL because the module does not exist yet.

- [ ] **Step 3: Implement the incident aggregator**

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

- [ ] **Step 4: Re-run the incident tests**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_incident_aggregator.py`

Expected: PASS

### Task 3: Integrate Final Labels and Incidents into Edge Results

**Files:**
- Modify: `edge-agent/app/main.py`
- Modify: `edge-agent/app/report_mapper.py`
- Modify: `edge-agent/tests/test_report_mapper.py`

- [ ] **Step 1: Apply guardrails and aggregation inside the edge flow**

```python
classification = {
    "llm_raw_label": parsed.label,
    "llm_confidence": parsed.confidence,
    "final_label": parsed.label,
    "final_reason": parsed.parse_status,
}
classification = apply_guardrails(
    flow={"five_tuple": flow.five_tuple.to_dict(), "flow_metadata": {"packet_count": flow.packet_count}},
    classification=classification,
    svm_confidence=anomaly["svm_confidence"],
)

incidents = aggregate_incidents(threats)
result["incidents"] = incidents
```

- [ ] **Step 2: Verify mapper compatibility**

Run:
- `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_guardrails.py`
- `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_incident_aggregator.py`
- `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_report_mapper.py`

Expected: PASS with incidents and final-label fields preserved.

### Task 4: Commit the Workstream

**Files:**
- Create: `edge-agent/app/classification_guardrails.py`
- Create: `edge-agent/app/incident_aggregator.py`
- Modify: `edge-agent/app/main.py`
- Modify: `edge-agent/app/report_mapper.py`
- Create: `edge-agent/tests/test_classification_guardrails.py`
- Create: `edge-agent/tests/test_incident_aggregator.py`
- Modify: `edge-agent/tests/test_report_mapper.py`

- [ ] **Step 1: Commit the guardrail and aggregation work**

```bash
rtk git add edge-agent/app/classification_guardrails.py edge-agent/app/incident_aggregator.py edge-agent/app/main.py edge-agent/app/report_mapper.py edge-agent/tests/test_classification_guardrails.py edge-agent/tests/test_incident_aggregator.py edge-agent/tests/test_report_mapper.py
rtk git commit -m "feat: add edge guardrails and incident aggregation"
```

Expected: one focused commit that only touches Workstream B files.
