# Completed Plans Archive Summary

> This document summarizes all completed workstreams and serves as the authoritative record of past implementation decisions.

## Phase 1: Edge/Central Collaboration (Completed 2026-04-13)

**Key Outcomes:**
- Renamed services: `edge-test-console -> console`, `agent-loop -> edge-agent`
- `EventPackageIn` became the primary case collaboration contract
- Evidence cache with 4-level retrieval: `summary_plus / evidence_plus / correlated_flows / raw_window`
- Central-to-edge actions: `increase_observation`, `track_entity`
- Case review loop: `ingest -> triage -> investigation -> resolution`

**Key Code Paths:**
- `edge-agent/app/central_reporter.py`: async upload client
- `edge-agent/app/report_mapper.py`: structured event package builder
- `edge-agent/app/evidence_cache.py`: TTL evidence cache
- `central-agent/app/review_loop.py`: 4-phase case review
- `central-agent/app/edge_client.py`: central-to-edge context pull

---

## Phase 2: Multi-Edge Collaboration (Completed 2026-04-15)

**WP-8 Multi-Edge Topology:**
- Docker compose configuration for multiple edge agents
- `EDGE_URL_MAP` environment-driven routing

**WP-9 Multi-Edge Validation & Governance:**
- Contract governance tests in `central-agent/tests/test_contract_governance.py`
- Multi-edge event package validation
- Cross-edge case/review/network analyze paths

**WP-10 Central Cross-Edge Correlation:**
- `correlation_summary` with `cross_edge_signals`, `time_window`
- Enhanced case detail with edge linkage context

**WP-11 Console Multi-Edge Control Plane:**
- `edge_ids` filtered `analyze_network`
- Cross-edge case display
- Resilient list/detail behavior

---

## Central Edge Model Service vLLM Migration (Completed 2026-04-17)

**Key Decisions:**
- Replaced `llm-service + llama.cpp + GGUF` with `central-edge-model-service + vLLM + HuggingFace weights`
- OpenAI-compatible `/v1/chat/completions` API
- Adapter integration hooks disabled by default
- `llm-service-engineer` agent retired; replaced by `central-edge-model-service-engineer`

**Key Code Paths:**
- `central-edge-model-service/`: new shared classification service
- `edge-agent/app/model_client.py`: OpenAI-compatible client abstraction

---

## Edge Classification Contract (Completed 2026-04-17)

**Key Outcomes:**
- Standardized classification labels: `Malware`, `C2`, `Suspicious`, `Benign`
- Confidence threshold: 0.85 for promotion, 0.95 for high-confidence
- Label normalization: `Botnet -> Malware`, `C&C -> C2`, `Other -> Suspicious`

---

## Edge Guardrail + Aggregation (Completed 2026-04-17)

**Key Outcomes:**
- SVM prefilter confidence threshold enforcement
- Guardrail triggers on low-confidence windows
- Aggregation logic for multi-window evidence

---

## Multi-Edge Routing (Completed 2026-04-17)

**Key Outcomes:**
- Console-side edge selection and broadcast mode
- Per-edge task tracking and status aggregation
- Broadcast comparison mode for multi-edge demo

---

## Runtime Stability Hardening (Completed 2026-04-18)

**Key Outcomes:**
- Edge model client failure path tests (missing content, non-string, connection error, timeout)
- Central-edge-model-service proxy layer hardening (invalid JSON, upstream timeout, HTTP error mapping)
- Contract and regression tests for adapter defaults, multi-edge model sharing, central-agent config isolation

---

## Console CPA-Inspired Redesign (Completed 2026-04-18)

**Key Outcomes:**
- Three-page structure: Overview (default), Workspace, Archive
- Non-sticky page headers
- CPA-style layout rhythm
- Split archive list/detail layout

---

## Streaming Windowed Workflow (Completed 2026-04-20)

**Key Outcomes:**
- Six-stage execution model: `packet_intake -> flow_sketch -> svm_prefilter -> windowed_reassembly -> deep_analysis -> archive_report`
- Post-SVM mixed window reassembly (`windowing.py`)
- Bounded deep-analysis scheduler (`deep_analysis_scheduler.py`)
- Console lifecycle awareness: `stalled` state instead of timeout-fail
- Real progress passthrough with `stage_counters`

**Key Code Paths:**
- `edge-agent/app/windowing.py`: packet/time/idle/FIN-RST window closure
- `edge-agent/app/deep_analysis_scheduler.py`: concurrency limits, queueing, promotion
- `console/backend/app/main.py`: soft/hard timeout semantics

---

## Strict Streaming Runtime + Task Recovery (Completed 2026-04-20)

**Key Outcomes:**
- Task recovery: refresh auto-resumes recent incomplete task
- Reconnect semantics for edge polling
- Runtime-driven progress surfaces
- Stalled state for missing heartbeat detection

---

## Single-Edge Workflow Reliability (Superseded by 2026-04-20)

The 2026-04-19 single-edge reliability fixes were subsumed by the 2026-04-20 streaming workflow implementation which provided more comprehensive coverage.
