---
name: ms06-central-agentic-runtime-research
description: MS-06 shadow investigation 脚手架所需事实
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-06 Research：Shadow investigation 脚手架

本切片只回答「能否在不替换 runner、不引入 pi-agent-core 的前提下，对同一次 run 做冻结 Case Eval 对照」。不研究 Graph 或 Session 状态机。

## 已核验事实

- `CentralAgentRunner.run` 已有 `store` 与 `case_id`；HTTP review 与 batch 都走同一入口。
- `compile_jit_context_frame` 只读、可重建；`score_mechanics` / `normalize_trace` 已能吃 runner trace。
- `AgentResult` 响应映射不枚举未知字段；增加 `shadow_eval` 不会改变 HTTP 契约。
- MS-05 未把 JIT frame 送进裁决载荷（TD-033）。

## 已接受方向

- 新开关 `CENTRAL_AGENTIC_SHADOW_ENABLED`，默认 false。
- 开启且有 case_id 时，在 completed / max_iter 终态编译 JIT frame 并打 mechanics 分，写入 `AgentResult.shadow_eval`。
- 关闭或编译失败时不改变生产结果。
- 不引入 pi-agent-core，不改 payload，不写 store。
