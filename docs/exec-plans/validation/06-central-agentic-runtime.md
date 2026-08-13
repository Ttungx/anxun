---
name: ms06-central-agentic-runtime-validation
description: MS-06 shadow-eval 脚手架证据
type: validation
status: passed
updated_at: 2026-08-13
---

# MS-06 Validation

本阶段验证默认关闭的 shadow-eval 脚手架，不是 pi-agent-core 替换。

## 已取得

- `CENTRAL_AGENTIC_SHADOW_ENABLED` 默认 false；关闭时 `shadow_eval is None`。
- 开启时 runner 终态附加 JIT frame + Case Eval mechanics；编译失败不打断生产 run。
- JSONL sidecar 按 case_id 追加记录；不写 timeline。
- `summarize_shadow_evals` 可做同案首末对照；少于 2 条则 incomplete。
- HTTP 响应映射不输出 `shadow_eval`。

## 未取得

- pi-agent-core Shadow Investigator（TD-034）。
- 与 current runner 的净收益对照及替换决定（TD-034）。
- hypothesis / abstain / resume / terminate 调查语义（TD-034）。

## 非声明

未宣称 Agent Execution Kernel 已替换 current runner，未宣称 pi-agent-core 已接入。
