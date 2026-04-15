# Phase 2 Work Package Plan Index

> **Archived:** This document is preserved for historical reference. Phase 2 was completed on 2026-04-15.
>
> **Note:** Internal file paths reference the original `docs/superpowers/plans/` location. These files are now archived in `docs/exec-plans/completed/superpowers-plans/`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement the selected work-package plan task-by-task. Steps inside each linked plan use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Phase 2 a single handoff document that lists every work-package plan, highlights safe parallelization boundaries, and provides ready-to-send prompts for separate Claude Code conversations.

**Architecture:** Treat each work package as its own delivery lane. `WP-9` owns validation closure, `WP-10` owns `central-agent` correlation semantics, and `WP-11` owns `console` control-plane usability. Keep cross-package coupling explicit so parallel work does not silently fight over response shapes.

**Tech Stack:** Markdown planning docs, existing repo execution plans, Claude Code handoff prompts

---

## Current Phase 2 Plan Set

- `WP-8` completed: `docs/superpowers/plans/2026-04-14-phase2-wp8-multi-edge-topology.md`
- `WP-9` completed in commit `5db1e18`: `docs/superpowers/plans/2026-04-14-phase2-wp9-multi-edge-validation-and-governance.md`
- `WP-10` completed in commit `2d41f81`: `docs/superpowers/plans/2026-04-14-phase2-wp10-central-cross-edge-correlation.md`
- `WP-11` completed in commit `1b6c1e8`: `docs/superpowers/plans/2026-04-14-phase2-wp11-console-multi-edge-control-plane.md`

## Parallelization Map

### Lane A: WP-9 Multi-Edge Validation and Governance

**Primary outcome:** make Phase 2 repeatable and auditable.

**Own these files first:**
- `central-agent/tests/test_central_agent_api.py`
- `central-agent/tests/test_contract_governance.py`
- `console/backend/tests/test_control_plane.py`
- `docs/references/deployment.md`
- `docs/exec-plans/tech-debt.md`

**Avoid expanding into:**
- frontend UI behavior beyond what is needed for backend validation
- new correlation-summary fields beyond the existing stable shape

### Lane B: WP-10 Central Cross-Edge Correlation Enhancement

**Primary outcome:** make `central-agent` case detail and review outputs explain cross-edge linkage.

**Own these files first:**
- `central-agent/app/storage.py`
- `central-agent/app/review_loop.py`
- `central-agent/tests/test_central_agent_api.py`
- `central-agent/tests/test_review_loop.py`
- `docs/references/api_specs.md`
- `docs/design-docs/architecture.md`

**Avoid expanding into:**
- console rendering details
- network-analysis trigger UX

### Lane C: WP-11 Console Multi-Edge Control Plane Enhancement

**Primary outcome:** make the operator experience usable across multiple edges.

**Own these files first:**
- `console/backend/app/main.py`
- `console/backend/app/central_client.py`
- `console/backend/tests/test_control_plane.py`
- `console/frontend/src/App.tsx`
- `console/frontend/src/components/CaseReviewPanel.tsx`
- `console/frontend/src/App.test.tsx`
- `console/frontend/src/types/api.ts`

**Avoid expanding into:**
- `central-agent` correlation rules beyond consuming the contract defined by `WP-10`
- TD tracking or Phase completion bookkeeping beyond UI-related doc updates

## Shared Guardrails

- `console` remains the single control-plane entry point.
- Each `edge-agent` must remain independently usable.
- Default cloud-bound data stays structured only; no raw `pcap`, raw `payload`, or full packet hex.
- Network-wide analysis remains manually triggered.
- Do not rewrite the archived Phase 1 plan.
- Do not silently rename shared response fields across `WP-10` and `WP-11`; if `WP-10` changes `correlation_summary`, `WP-11` must consume the same field names.

## Delivery Outcome

- `WP-9` closed the multi-edge validation path and governance checks.
- `WP-10` delivered cross-edge correlation signals and review context in `central-agent`.
- `WP-11` completed the console-side scoped analysis and case review usability work.
- These plan docs now serve as the archived implementation baseline for Phase 2 delivery and future regression work.

## Claude Code Kickoff Prompts

### Prompt A: WP-9

```text
请严格执行 `docs/superpowers/plans/2026-04-14-phase2-wp9-multi-edge-validation-and-governance.md`。

要求：
1. 只做 WP-9，不扩展到 WP-10 或 WP-11。
2. 先补测试，再跑失败，再做最小实现，再回归。
3. 严格遵守仓库红线：禁止默认原始 pcap/payload 上云，console 仍是唯一控制台。
4. 完成后给我：修改文件清单、执行过的验证命令、是否满足计划、剩余风险。
5. 未经确认不要提交 commit。
```

### Prompt B: WP-10

```text
请严格执行 `docs/superpowers/plans/2026-04-14-phase2-wp10-central-cross-edge-correlation.md`。

要求：
1. 只做 WP-10，主要工作范围限制在 `central-agent` 与相关文档。
2. 先补测试，再跑失败，再做最小实现，再回归。
3. `correlation_summary`、`review_scope`、`top_signals` 这些字段名必须前后一致，方便后续 console 对接。
4. 不要扩展 console UI，不要动 Phase 1 文档。
5. 完成后给我：修改文件清单、验证命令结果、API/文档新增字段说明、剩余风险。
6. 未经确认不要提交 commit。
```

### Prompt C: WP-11

```text
请严格执行 `docs/superpowers/plans/2026-04-14-phase2-wp11-console-multi-edge-control-plane.md`。

要求：
1. 只做 WP-11，重点是 console backend + frontend 的多 Edge 控制面体验。
2. 先补测试，再跑失败，再做最小实现，再回归。
3. 如果要消费 `correlation_summary`，请以 `docs/superpowers/plans/2026-04-14-phase2-wp10-central-cross-edge-correlation.md` 中定义的字段名为准。
4. 案件列表在详情加载失败时必须保持可见，不能因为局部失败让控制面不可用。
5. 完成后给我：修改文件清单、验证命令、交互变化说明、剩余风险。
6. 未经确认不要提交 commit。
```

---

## Self-Review

- Spec coverage: This index covers every Phase 2 work package, clarifies ownership, and gives parallel handoff prompts for three independent Claude Code conversations.
- Placeholder scan: No deferred handoff notes or vague follow-up markers remain.
- Type consistency: The index uses the same `WP-9`, `WP-10`, `WP-11`, `correlation_summary`, and `edge_ids` terminology as the linked plans.
