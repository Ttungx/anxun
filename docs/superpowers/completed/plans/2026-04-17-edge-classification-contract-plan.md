# Edge Classification Contract Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Introduce a strict JSON-based edge classification contract so downstream guardrails and presentation layers consume stable fields instead of free-form text parsing.

**Architecture:** Add one focused helper module for prompt generation and response parsing, then integrate it into the existing edge flow with tests that lock in JSON-only behavior and conservative fallback semantics.

**Tech Stack:** Python, FastAPI, dataclasses, pytest

---

## File Structure

- Create: `edge-agent/app/classification_contract.py`
  - Owns prompt construction, label normalization, parse failure handling, and parse metadata.
- Modify: `edge-agent/app/traffic_tokenizer.py`
  - Delegates classification prompt/response handling to the contract helper.
- Modify: `edge-agent/app/main.py`
  - Reads structured parse results instead of keyword scanning.
- Create: `edge-agent/tests/test_classification_contract.py`
  - Locks in contract behavior and failure fallback.

---

### Task 1: Lock the JSON Contract with Tests

**Files:**
- Create: `edge-agent/tests/test_classification_contract.py`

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


def test_parse_classification_response_downgrades_invalid_json_to_suspicious():
    result = parse_classification_response("Classification: not normal")

    assert result.label == "Suspicious"
    assert result.parse_status == "parse_failed"
    assert result.guardrail_candidate is True
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_contract.py`

Expected: FAIL with missing module or missing symbol errors.

### Task 2: Implement the Contract Helper

**Files:**
- Create: `edge-agent/app/classification_contract.py`

- [ ] **Step 1: Add the minimal helper implementation**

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

- [ ] **Step 2: Re-run the contract tests**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_contract.py`

Expected: parser-focused tests PASS.

### Task 3: Integrate the Contract into Edge Classification

**Files:**
- Modify: `edge-agent/app/traffic_tokenizer.py`
- Modify: `edge-agent/app/main.py`

- [ ] **Step 1: Replace free-form parsing with the helper**

```python
from .classification_contract import build_classification_prompt, parse_classification_response

prompt = build_classification_prompt(
    flow_text=flow_text,
    five_tuple=flow.five_tuple.to_dict(),
)
llm_response = await call_llm_service(prompt, max_tokens=96)
parsed = parse_classification_response(llm_response.get("content", ""))
```

- [ ] **Step 2: Verify the contract remains green after integration**

Run: `rtk /root/anxun/.venv/bin/python -m pytest -q edge-agent/tests/test_classification_contract.py`

Expected: PASS with integration-specific regressions avoided.

### Task 4: Commit the Workstream

**Files:**
- Create: `edge-agent/app/classification_contract.py`
- Modify: `edge-agent/app/traffic_tokenizer.py`
- Modify: `edge-agent/app/main.py`
- Create: `edge-agent/tests/test_classification_contract.py`

- [ ] **Step 1: Commit the contract work**

```bash
rtk git add edge-agent/app/classification_contract.py edge-agent/app/traffic_tokenizer.py edge-agent/app/main.py edge-agent/tests/test_classification_contract.py
rtk git commit -m "feat: add structured edge classification contract"
```

Expected: one focused commit with only Workstream A files.
