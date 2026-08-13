---
name: ms06-central-agentic-runtime-development
description: MS-06 Shadow investigation 脚手架实现授权
type: development-spec
status: implemented
updated_at: 2026-08-13
---

# MS-06 Development Spec：Shadow investigation 脚手架

本切片只做默认关闭的 runner shadow-eval。不替换 current runner，不引入 pi-agent-core。

## WP0（已落实）

- 新增 `app/agent/shadow_eval.py`：`shadow_agentic_enabled()` + `shadow_eval_run(...)`。
- `AgentResult.shadow_eval` 可空；响应映射不输出该字段。
- `CentralAgentRunner.run` 在 completed / max_iter 终态按需附加 shadow-eval。
- 编译失败不得打断生产 run。

## WP1（已落实）

- 新增 `app/agent/shadow_ledger.py`：JSONL sidecar（`*.shadow-eval.jsonl`），按 case_id 追加可对照记录。
- runner 在算出 `shadow_eval` 后写入账本；关闭开关时不落盘。
- 不写 case timeline / correction；不改 HTTP 契约。

## WP2（已落实）

- `summarize_shadow_evals(store, case_id)`：同案首末对照；少于 2 条则 `complete=false`。
- 只比较 hash / terminal / mechanics_passed，不解释模型质量。
- 不改 HTTP 契约，不引入 pi-agent-core。

## 不变量

- `runner.run` 的 payload 仍是 `bundle.to_dict()`。
- `CENTRAL_AGENTIC_SHADOW_ENABLED` 默认 false。
- 不改 `case_eval.py` mechanics、不改 `intent_router`、不写 case/timeline store。
- shadow 账本不是第二事实库，删除 sidecar 不影响领域状态。

## 验证

- 默认关闭时 `shadow_eval is None`，现有 runner 测试保持绿色。
- 开启 + 真实 store：返回 `frame_hash` 与 mechanics；timeline 条数不变。
- 定向：`pytest services/central-agent/tests/test_shadow_eval.py services/central-agent/tests/test_shadow_ledger.py services/central-agent/tests/test_agent_runner.py services/central-agent/tests/test_case_eval.py services/central-agent/tests/test_jit_context_compiler.py`
