---
name: ms07-selective-multi-agent-research
description: MS-07 Delegation Gate 所需事实
type: research
status: resolved
updated_at: 2026-08-13
---

# MS-07 Research：默认拒绝的 Delegation Gate

本切片只回答「未证明净收益时如何机械拒绝委派」。不创建 sub-agent。

## 已核验事实

- 生产仍是单 `CentralAgentRunner`；无 sub-agent 运行时。
- MS-06 未引入 pi-agent-core（TD-034）；无独立调查 Session 可挂载子代理。
- Roadmap 要求：未证明收益的场景保持单 Agent，且能解释拒绝原因。

## 已接受方向

- 纯函数 `evaluate_delegation`：开关关闭或缺少显式允许时一律 `allow=false`。
- 拒绝原因可审计：`DELEGATION_DISABLED` / `DELEGATION_DEFAULT_DENY`。
- 不接线 runner，不创建进程或工具子调用。
