---
name: active-plan
description: 探微 MS-05 Investigation Context 入口
type: pointer
status: active
updated_at: 2026-08-13
---

# 当前执行计划

MS-00～MS-04 已关闭（MS-03 cutover=TD-031；MS-04 完整状态机=TD-032）。[MS-05](roadmaps/05-investigation-context-substrate.md) 是唯一 active Milestone。本切片只做 JIT Context 隔离，复用 F0 compiler，不建 Graph。

## 当前门

- Graph/Context 不得成为第二事实库；投影必须可从 store 重建。
- 不改 CaseViewBundle 生产接线（`main.py` / `batch_adjudicator`）。
- Agent 不能通过写图绕过 Domain 状态机。
- 不自动把调查记忆晋升为制度知识。

## 已完成（本 Milestone 内）

- WP0：`compile_jit_context_frame` 按需扩大 timeline，同 store 可重建。
- WP1：`GET /api/v1/cases/{case_id}/jit-context` 默认关闭；不替换裁决载荷。

## 下一步

WP2：给 JIT frame 项补齐 trust / sensitivity / completeness，仍不建 Graph，不接线生产 runner。
