---
name: ms05-investigation-context-substrate-development
description: MS-05 JIT Context 隔离实现授权
type: development-spec
status: implemented
updated_at: 2026-08-13
---

# MS-05 Development Spec：JIT Context 隔离

用户已授权按 MS-02→MS-08 持续推进。本切片只做 store 可重建的 JIT 展开，不建 Graph。

## WP0（已落实）

- 新增 `services/central-agent/app/context_jit.py`：`compile_jit_context_frame(store, case_id, *, timeline_limit=..., ...)`。
- 只调用 `build_case_view_bundle` + `compile_context_frame_from_bundle`；不复制检索/sanitize。
- `compiler_version = context-compiler/jit-v1`；budget 记录 `expand_axis=timeline`、requested/filled limit。
- 不写 store，不调用 FetchEdgeContext。
- 不改 `main.py` / `batch_adjudicator` / `CaseViewBundle` 字段。

## WP1（已落实）

- `GET /api/v1/cases/{case_id}/jit-context` 调用 `compile_jit_context_frame`。
- `CENTRAL_CONTEXT_SHADOW_ENABLED` 默认关闭；关闭时 404 `CONTEXT_SHADOW_DISABLED`。
- 不把 JIT frame 送进 `runner.run("adjudicate", ...)`；不写 store。

## 不变量

- 生产 runner 仍吃 `bundle.to_dict()`。
- `CENTRAL_CONTEXT_SHADOW_ENABLED` 默认 false。
- 拒绝字段仍走 `security.is_denied_intel_field`；omission 不存原文。
- 现有 `test_context_compiler.py` / `test_case_eval.py` / `test_jit_context_compiler.py` 必须保持绿色。

## 验证

- 新测试：同 store 哈希稳定；追加 timeline 后哈希变化；更大 `timeline_limit` 比默认编译包含更多 timeline item；shadow/read_only 仍为 true。
- 定向：`pytest services/central-agent/tests/test_context_compiler.py services/central-agent/tests/test_jit_context_compiler.py services/central-agent/tests/test_jit_context_route.py services/central-agent/tests/test_case_eval.py`。

## WP2（已落实）

- JIT frame 每个 item 带 `trust` / `sensitivity` / `completeness` 与 EvidenceRef。
- 省略路径下的 item 标 `restricted`；store 投影标 `trust=store`。
- 不改 CaseViewBundle，不把 frame 送进 runner。
