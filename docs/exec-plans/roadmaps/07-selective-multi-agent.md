---
name: ms07-selective-multi-agent
description: 只在证明净收益的 Case 场景启用受限短生命周期 sub-agent
type: milestone
status: validated
updated_at: 2026-08-13
---

# MS-07：选择性多 Agent

## 关闭范围（2026-08-13）

本 Milestone 以 **默认拒绝的 Delegation Gate** 关闭，不是多 Agent 运行时。

已验证：开关默认关；开启后仍 deny，除非显式允许；拒绝原因可审计。

未晋升（[TD-035](../tech-debt.md)）：按场景委派、sub-agent、Artifact、净收益对照。

后续不得把本次关闭写成「多 Agent 已上线」。

## 可验证结果

默认单 Investigator 保持主路径；只有通过 Delegation Gate 且在特定 Case 场景证明效果—成本净收益时，才创建独立上下文、只读优先、短生命周期的 sub-agent。

## 依赖

- MS-06 的稳定单 Agent baseline、Investigation Session、Context/Artifact 契约和 Agent Eval；
- MS-04 的 Derived Claim 隔离、权限、审计和 Resolution Policy；
- 可并行、信息量超过单窗口或需要独立批判的实际 Case 场景。
- MS-F0 的通用 artifact identity/lineage 原语；它不等于已实现 Investigation Artifact。

## 范围

- Lead Investigator 与 Delegation Gate；
- Evidence、Correlation、Critic、Action Risk 等候选角色的最小集合；
- 独立上下文、预算、工具 capability 和停止条件；
- Investigation Artifact、稳定引用、冲突和不确定性 handoff；
- Artifact 的不可信输入处理与 Derived Claim 隔离；
- 单 Agent 与多 Agent 的按场景效果、成本、延迟和安全对照。

## 非目标

- 不按服务数量宣称多 Agent；
- 不在 Edge 热路径引入认知型多 Agent；
- 不共享完整对话，不通过多数投票解决事实冲突；
- 不设置覆盖所有 Case 的全局多 Agent 开关。

## JIT Research 问题

- 哪些 Case 具有可独立分解、并行价值和足够收益上限？
- Delegation Gate 如何避免低价值拆分与成本失控？
- Artifact 最小契约如何保留来源、范围、反证和未决项？
- Critic/Action Risk 是否比确定性 evaluator 或工具更有效？
- 冲突结果如何回到 Lead 和 Resolution Policy，而不伪造共识？

## 退出门

- 至少一个明确 Case 场景相对单 Agent 基线证明净收益；
- 未证明收益的场景保持单 Agent，且能解释拒绝 delegation 的原因；
- sub-agent 无事实写入、裁决和动作权限；
- Artifact 可审计、可引用、可过期并经过不可信输入处理；
- 预算、并发和取消可控，失败不破坏 Lead Session；
- 功能可按场景关闭并回退单 Agent。

## 风险与回滚

主要风险是成本、复杂度和虚假共识。采用按场景 allowlist、硬预算、独立 trace 和单 Agent fallback；如果净收益不足，不把多 Agent 叙事当交付目标。

## 晋升位置

通过后更新 Central 协作架构、Artifact/Delegation 契约、评估和运维文档；未晋升角色只保留实验记录。
