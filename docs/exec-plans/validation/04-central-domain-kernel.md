---
name: ms04-central-domain-kernel-validation
description: MS-04 Policy enforce 门证据
type: validation
status: passed
updated_at: 2026-08-13
---

# MS-04 Validation

本阶段验证 Policy enforce 门，不是完整 Case/Incident 状态机。

## 已取得

- `CENTRAL_DOMAIN_POLICY_ENFORCE` 默认 false，dry-run 仍可写。
- enforce 开启后，终态 Case 再 resolve 返回 `ok=false` / `DOMAIN_POLICY_DENIED`，store 不写。
- HTTP review / human-review / agent resolve 检查 `DomainResult.ok`。
- `test_domain_policy_enforce.py` 与 human-review / central-agent API 测试通过。

## 未取得

- 完整 Case/Incident 状态机替换（TD-032）。
- A0–A5 权限矩阵与 Investigation Session 跨进程恢复（TD-032）。
- Policy 默认 enforce 上线（TD-032）。

## 非声明

未宣称 Domain Kernel 已替换 current runner，未宣称 Policy 已默认阻断现网。
