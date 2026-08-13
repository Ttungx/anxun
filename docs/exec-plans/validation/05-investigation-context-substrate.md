---
name: ms05-investigation-context-substrate-validation
description: MS-05 JIT Context 隔离证据
type: validation
status: passed
updated_at: 2026-08-13
---

# MS-05 Validation

本阶段验证 JIT Context 隔离，不是分层记忆或双图。

## 已取得

- `compile_jit_context_frame` 按需扩大 timeline，同 store 哈希可重建，追加 timeline 后哈希变化。
- `GET /api/v1/cases/{case_id}/jit-context` 默认关闭；关闭时 404 `CONTEXT_SHADOW_DISABLED`；开启时返回 sealed shadow frame。
- JIT item 具备引用、`trust`、`sensitivity`、`completeness`；省略路径标 `restricted`。
- 生产 runner 仍吃 `bundle.to_dict()`；JIT 路径不写 store。

## 未取得

- Factual / Hypothesis Graph 与 memory tier M0–M4（TD-033）。
- current runner 的 JIT pull 对照与替换（TD-033）。
- 调查记忆自动晋升为制度知识（明确非目标）。

## 非声明

未宣称 Graph 已成为调查基座，未宣称裁决载荷已切换到 ContextFrame。
