---
name: ms04-central-domain-kernel-development
description: MS-04 Domain / Policy Kernel 实现授权
type: development-spec
status: implemented
updated_at: 2026-08-13
---

# MS-04 Development Spec：Domain / Policy Kernel

用户已授权按 MS-02→MS-08 持续推进。本切片只做 Policy enforce 门。

## WP0（当前）

- `DomainCommandService.policy_enforce` 默认关闭。
- enforce 开启时，resolve / request_human_review / submit_human_review 在 policy deny 时不写 store。
- HTTP 与 agent 路径检查 `DomainResult.ok`。
- 现网默认 dry-run + 不 enforce，行为与 F0 兼容。

## 不变量

- Agent/LLM 不能绕过 DomainCommand 写权威 Case。
- 出境 deny-list 不变。
- 不切换完整 Case/Incident 状态机。
