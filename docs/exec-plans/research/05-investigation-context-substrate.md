---
name: ms05-investigation-context-substrate-research
description: MS-05 JIT Context 隔离所需事实
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-05 Research：JIT Context 隔离

本切片只回答「能否在不建第二事实库、不改生产 runner 的前提下，按需扩大 store 已有视图」。不研究图数据库或 memory tier 晋升。

## 已核验事实

- F0 已有 `compile_context_frame` / `compile_context_frame_from_bundle`：bundle → 密封 `ContextFrame`，默认 `shadow=True` / `read_only=True`。
- `CENTRAL_CONTEXT_SHADOW_ENABLED` 默认 false；compiler 无生产调用方。生产仍走 `build_case_view_bundle` → `runner.run("adjudicate", bundle.to_dict())`。
- `build_case_view_bundle` 已接受 `timeline_limit`，并从 `store.list_case_timeline` 取值。扩大窗口不必新写检索。
- `_sanitize` 已共享 deny-list / string_compact / list top-K；`OmissionRecord` 不存原始内容。
- `ContextFrame.seal()` 哈希排除 `created_at`，同输入可复现。
- `services/central-agent/app/eval/` 不存在；mechanics scorer 在 `case_eval.py`。

## 已接受方向

- 新增 `compile_jit_context_frame`：调用现有 `build_case_view_bundle` + `compile_context_frame_from_bundle`，用更大 `timeline_limit` 做按需展开。
- 版本记为 `context-compiler/jit-v1`；不改 `shadow-v1` 哈希语义。
- 不接线 `main.py` / `batch_adjudicator`。
- 负向证明：同一 store 两次编译哈希相同；store 追加 timeline 后哈希变化。

## 明确不做

- Factual/Hypothesis Graph、memory tier M0–M4、替换 CaseViewBundle 生产载荷。
- 把 JIT frame 送进 current runner。
