---
name: ms07-selective-multi-agent-development
description: MS-07 Delegation Gate 实现授权
type: development-spec
status: implemented
updated_at: 2026-08-13
---

# MS-07 Development Spec：默认拒绝的 Delegation Gate

本切片只做默认拒绝门。不创建 sub-agent，不改 runner。

## WP0（已落实）

- 新增 `app/agent/delegation_gate.py`：`delegation_enabled()` + `evaluate_delegation(...)`。
- `CENTRAL_DELEGATION_ENABLED` 默认 false。
- 即使开启，默认仍 deny，除非显式 `explicit_allow=true`（仅供测试/未来 allowlist）。
- 不写 store，不改 HTTP，不注册工具。

## 不变量

- 默认单 Investigator。
- 拒绝必须带可审计 reason。
- 不共享对话，不投票解决事实。
